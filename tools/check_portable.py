#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""便携包**判据**（票 06/09/10 共用的一份）：一棵解开的包树到底是不是"解压即用"的那个包。

## 为什么判据要独立成一份

打包脚本自己说"我打好了"是自证。真正要回答的是三个问题，而且都要在**解开的树上**回答：

  1. 包里的东西与清单说的是同一件事吗（少了 / 多了 / 被改了）？
  2. 包里有没有**构建机的绝对路径**（票 06 的用户故事 13）？
  3. 该在的组件都在吗（Qt 白名单、CRT 文件集、运行时、许可），而且**没有**不该在的（sqldrivers、
     translations、dxcompiler.dll、debug DLL）？
  4. 这棵树**用得起来**吗（菜单每一行都接在一处真的落点上、一个脚本能走完导入/擦洗/存读那条路、
     控件树建得起来、界面文案目录的键齐全），而且包内 README 的那一节与**这个二进制自己**报的菜单表逐字一致？
  5. 票 07 这棵树里的**命令行程序自己**能当宿主吗（净化环境里起会话 -> 经端口读一次会话、
     含装载一个测试样机 -> 把它收掉）？

于是本文件只做一件事：给定一棵树，逐条判，**每一条都会红**。打包脚本在打 zip 之前调用它
（"暂存目录缺一个必需文件 ⇒ 打包失败"就是这条），验收与环境净化后的反证也调用它。

第 4 条与前三条的形状不同：它要**真的跑那棵树里的 exe**（净化环境、cwd 在包外、输入从包外带进去，
见 check_window_path）。于是"包打得出来"这件事本身就意味着"窗口点得动"—— 缺了它，
"解压即用"只覆盖到"起得来、画得出图"，覆盖不到用户拿到包后的第一件事（点菜单）。

## 这一本住在哪几份里

这一整本按概念分住在下面几份里（每一份一个概念）。**只有本模块是对外的入口**：`--root` 判的那一趟
（check_tree）、`--self-test` 的自证、以及 `check_portable.<名字>` 这个表面都只在这里 —— 判据（tests/）
与打包入口（tools/pack_portable.py）读的是**这个名字下面的那些名字**，不是文件。

  * `tools/check_portable_tree.py` —— 包这棵树的形状（清单对账 / 必需项 / 禁令 / 许可证）；
  * `tools/check_portable_window.py` —— 包内那台窗口：净化环境里跑一遍 + 判它跑出来的读数；
  * `tools/check_portable_readme.py` —— 包内 README 与那个二进制自报的菜单逐字一致；
  * `tools/check_portable_host.py` —— 包内那个产品当宿主（窗口的控制端口 / 命令行那一条手势）；
  * `tools/check_portable_docs.py` —— 随包文本文件与三份文档 == 那个出口。

## 用法

    <python> tools/check_portable.py --root <解开的包树>
    <python> tools/check_portable.py --root <树> --no-closure     # 跳过导入表闭包（快一点）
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
import portable_common as common
import python_embed        # noqa: E402
import verify_qt           # noqa: E402

# 下面这些名字**定义**在上面那几份里（每一处只有一份定义）；这里只把它们重新绑进本模块的名字空间。
# 判据（tests/）与打包入口（tools/pack_portable.py）读的是 `check_portable` 这个名字下面的名字，
# 不是文件 —— 「随包判据只有一份入口」这条性质靠的就是这一段。
from check_portable_tree import (
    BAKED_HOME_RE, NOT_A_PATH, declared_python_root, local_needles,
    check_manifest, check_tree_matches_manifest, check_required, PLUGIN_DIRS,
    is_qt_debug_binary, check_forbidden, check_no_machine_paths, check_licenses
)
from check_portable_window import (
    WINDOW_PATH_ENTRY, WINDOW_PATH_STRAY_ARGUMENT, WINDOW_PATH_MODEL, WINDOW_PATH_MOTION,
    WINDOW_PATH_PROJECT, WINDOW_PATH_TIMEOUT, FIXTURES_DIR, MENU_CELL,
    fixture_facts, model_facts, run_in_the_package, run_window_script,
    window_path_script, read_the_menu_table, packaged_actions, check_menu_wiring, check_window_path,
    check_window_path_entry_name, catalog_rows, CATALOG_MENU_KEYS, the_suffix_of,
    check_catalog_keys, check_the_capability_table
)
from check_portable_host import (
    PORT_LINE_RE, PORT_PREFERENCE_FILE, PORT_PUBLISHED_FILE, PORT_TIMEOUT,
    port_line_fields, copy_package_outside, ask_json_at, PackagedPort,
    check_control_port_in_purified_env, check_control_port_preference_off, SESSION_LINE_RE, DATA_ROOT_LINE_RE,
    HOST_PATH_TIMEOUT, PORT_PROBE_TIMEOUT, packaged_script_problems, the_packaged_script,
    one_line, printed_lines, session_lines,
    as_count, reported_data_root, run_the_packaged_cli,
    collect_the_host, check_the_windowless_host_in_a_purified_env
)
from check_portable_readme import (
    package_catalog, catalog_row, check_readme_walkthrough, README_PREFIX,
    README_SUFFIX, check_readmes, check_readme_language_scope
)
from check_portable_docs import (
    packaged_api_exit, check_text_files, check_api_doc, check_api_internal_doc,
    check_skill_doc, check_control_port_doc
)

__all__ = [
    "BAKED_HOME_RE", "CATALOG_MENU_KEYS", "DATA_ROOT_LINE_RE", "FIXTURES_DIR", "HOST_PATH_TIMEOUT",
    "MENU_CELL", "NOT_A_PATH", "PLUGIN_DIRS", "PORT_LINE_RE",
    "PORT_PREFERENCE_FILE", "PORT_PROBE_TIMEOUT", "PORT_PUBLISHED_FILE", "PORT_TIMEOUT",
    "PackagedPort", "README_PREFIX", "README_SUFFIX", "SESSION_LINE_RE",
    "WINDOW_PATH_ENTRY", "WINDOW_PATH_MODEL", "WINDOW_PATH_MOTION", "WINDOW_PATH_PROJECT",
    "WINDOW_PATH_STRAY_ARGUMENT", "WINDOW_PATH_TIMEOUT", "as_count", "ask_json_at", "catalog_row",
    "catalog_rows", "check_api_doc", "check_api_internal_doc", "check_catalog_keys",
    "check_control_port_doc",
    "check_control_port_in_purified_env", "check_control_port_preference_off", "check_forbidden", "check_licenses",
    "check_manifest", "check_menu_wiring", "check_no_machine_paths", "check_readme_language_scope",
    "check_readme_walkthrough", "check_readmes", "check_required", "check_skill_doc",
    "check_the_capability_table", "check_text_files",
    "check_the_windowless_host_in_a_purified_env", "check_tree", "check_tree_matches_manifest", "check_window_path",
    "packaged_script_problems", "printed_lines", "the_packaged_script",
    "check_window_path_entry_name", "collect_the_host", "copy_package_outside", "declared_python_root",
    "fixture_facts", "is_qt_debug_binary", "local_needles", "main", "model_facts", "one_line",
    "package_catalog", "packaged_actions", "packaged_api_exit", "port_line_fields",
    "read_the_menu_table", "reported_data_root", "run_in_the_package", "run_the_packaged_cli",
    "run_window_script", "self_test", "session_lines", "strip_walkthrough_bullet", "the_suffix_of",
    "window_path_script",
]


def check_tree(root, closure=True, needles=None):
    """全部判据。-> (rc, [行], manifest 或 None)。**每一行都以 [OK]/[FAIL] 开头**。"""
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return 2, ["[FAIL] this is not an unpacked package tree: %s" % root], None
    lines = ["[INFO] the criteria: %s (Qt pin %s, shipped CPython %s / pinned series %s)"
             % (root, verify_qt.QT_VERSION, python_embed.SHIPPED_VERSION,
                python_embed.SERIES)]
    rc, more, manifest = check_manifest(root)
    lines += more
    if rc != 0:
        return rc, lines, None
    for check in (lambda: check_tree_matches_manifest(root, manifest),
                  lambda: check_required(root, manifest),
                  lambda: check_text_files(root),
                  lambda: check_api_doc(root),
                  lambda: check_api_internal_doc(root),
                  lambda: check_skill_doc(root),
                  lambda: check_control_port_doc(root),
                  lambda: check_forbidden(root),
                  lambda: check_no_machine_paths(root, needles),
                  lambda: check_licenses(root),
                  lambda: python_embed.check_package_runtime(root),
                  lambda: deploy_crt.check_single_vcruntime(root)):
        rc, more = check()
        lines += more
        if rc != 0:
            return rc, lines, manifest
    if closure:
        tool, tried = common.find_dependency_tool()
        if tool is None:
            lines.append("[FAIL] the tool that reads import tables was not found (the closure needs it): %s"
                         % "; ".join(tried))
            return 2, lines, manifest
        rc, more = deploy_qt.dependency_closure(root, tool)
        lines += more
        if rc != 0:
            return rc, lines, manifest
    # 票 06：最后几条 —— "点得动"与"文档说的是菜单里的那些项" 
    #   为什么放在最后：前面几条是"包里有没有正确的文件"，这几条是"这些文件合起来是不是一个能用的窗口"
    #   （要真的跑它）。判据自己会造一个**包外**的工作目录、把输入从包外带进去（见 check_window_path）。
    rc, more = check_menu_wiring(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more, blob = check_window_path(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_the_capability_table(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_readmes(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    # 票 15：spec 的「既有的包缝」点名的那三件新增的事 ——
    #   窗口路径走**新入口名**、界面文案目录真的被读到了、控制端口在净化环境里真的连得上。
    #   同样放在最后：它们都要**真的起包里那个 exe**（前一条已经把包的可运行性前提立住了）。
    rc, more, _entry_blob = check_window_path_entry_name(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    for language in common.package_languages():
        rc, more = check_catalog_keys(root, language=language)
        lines += more
        if rc != 0:
            return rc, lines, manifest
    rc, more = check_readme_language_scope(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_control_port_in_purified_env(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    rc, more = check_control_port_preference_off(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    # 票 07：解压出来的那个命令行程序**自己**也要能当宿主（起会话 -> 经端口读一次会话 -> 收掉）。
    #   与上面两族同一个理由放在最后：它要**真的跑**那棵树里的 exe，而且跑的是命令行那一半
    #   （窗户那一半在上面几条里已经点过了）。
    rc, more = check_the_windowless_host_in_a_purified_env(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    return 0, lines, manifest


# ============================ 自证要用的那个小动作（票 06） ============================


def strip_walkthrough_bullet(tree, label):
    """把包内 README 那一节里以 <label> 开头的那一条**整行**删掉（票 06 的反证⑩用它）。"""
    path = os.path.join(tree, common.README_NAME)
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    kept = [line for line in lines
            if not line.startswith(common.README_WALKTHROUGH_PREFIX + label)]
    if len(kept) == len(lines):
        raise AssertionError("README has no entry %r (the counter-evidence did not delete anything)" % label)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(kept) + "\n")


# ============================ 自证（在副本上做每条反证） ============================

def self_test(root, needles=None):
    """在一份**副本**上逐条做反证；每条都要红，复原之后要绿。返回 rc。"""
    failures = []

    def note(ok, tag, extra=""):
        print("[%s] %s%s" % ("OK " if ok else "BAD", tag, (": " + extra) if extra else ""))
        if not ok:
            failures.append(tag)

    base = tempfile.mkdtemp(prefix="mmdm-check-selftest-")
    try:
        rc, lines, _manifest = check_tree(root, closure=False, needles=needles)
        note(rc == 0, "positive control: the real package must be green (rc=%d)" % rc,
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
            rc, lines, _manifest = check_tree(tree, closure=False, needles=needles)
            blob = "\n".join(lines)
            note(rc == 2 and expect_needle in blob,
                 "%s => red and names %r (rc=%d)" % (tag, expect_needle, rc),
                 " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])

        # 反证①：删掉一个必需 DLL（Qt 的平台插件 —— 少了它 GUI 起不来）
        platform_plugin = [rel for rel in deploy_qt.whitelist_paths()
                           if "platforms/" in rel and "offscreen" not in rel][0]
        probe("missing-dll", lambda tree: os.remove(
            os.path.join(tree, platform_plugin.replace("/", os.sep))), platform_plugin,
            "counter-evidence 1: delete %s" % platform_plugin)
        # 反证①b：删掉一个核心 DLL
        offscreen_plugin = [rel for rel in deploy_qt.whitelist_paths() if "offscreen" in rel][0]
        core_library = common.QT_LIBRARY_WHITELIST[1]
        probe("missing-core", lambda tree: os.remove(os.path.join(tree, core_library.replace("/", os.sep))),
              os.path.basename(core_library), "counter-evidence 1b: delete %s" % core_library)
        # 反证②：把构建机的绝对路径塞回包里（就是"MMDM_PYTHON_HOME 又变成绝对路径"那件事）
        needle = (needles or local_needles())[0]

        def inject(tree):
            """把一个**真的**构建机绝对路径写进 mmdm.exe，并同步清单里它的大小与 sha256。

            为什么必须同步（实测踩过）：不同步的话判据先卡在"mmdm.exe 的大小对不上"—— 那是**另一条**
            判据，"包里有没有构建机绝对路径"这条根本没被走到，于是这条反证红得不是地方
            （test_11_portable_package 的 proof 2 是同一件事，那里的注释也写着）。
            """
            target = os.path.join(tree, common.CLI_PACKAGE_NAME)
            with open(target, "ab") as handle:
                handle.write(("\n" + needle + "\n").encode("utf-8"))
            manifest_file = os.path.join(tree, common.MANIFEST_NAME)
            manifest = common.read_json(manifest_file)
            for entry in manifest["files"]:
                if entry["path"] == common.CLI_PACKAGE_NAME:
                    entry["size"] = os.path.getsize(target)
                    entry["sha256"] = common.sha256_file(target)
            common.write_json(manifest_file, manifest)
        probe("machine-path", inject, "the build machine absolute path", "counter-evidence 2: write a build machine absolute path into mmdm.exe")
        # 反证③：把包里的 python314.dll 改名（依赖的到底是不是包内那一份）
        runtime_first = python_embed.package_runtime_paths()[0]
        runtime_renamed = "python313.dll" if common.IS_WINDOWS else "libpython313.so.9"

        def rename_dll(tree):
            os.replace(os.path.join(tree, runtime_first.replace("/", os.sep)),
                       os.path.join(tree, os.path.dirname(runtime_first.replace("/", os.sep)) or tree,
                                    runtime_renamed))
        probe("renamed-dll", rename_dll, os.path.basename(runtime_first),
              "counter-evidence 3: rename %s" % runtime_first)
        # 反证④：改一个字节（清单的 sha256 立刻对不上）
        def flip(tree):
            path = os.path.join(tree, core_library.replace("/", os.sep))
            with open(path, "r+b") as handle:
                handle.seek(1024)
                byte = handle.read(1)
                handle.seek(1024)
                handle.write(bytes([byte[0] ^ 0xFF]))
        probe("flipped-byte", flip, "sha256", "counter-evidence 4: change one byte")
        # 反证⑤：从 notices 里删掉 Qt 那一条
        def drop_notices(tree):
            path = os.path.join(tree, "licenses", "THIRD_PARTY_NOTICES")
            with io.open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace("Qt", "Qx"))
        probe("drop-notices", drop_notices, "THIRD_PARTY_NOTICES", "counter-evidence 5: change the Qt entry in the notices")
        # 反证⑥：多放一个白名单之外的 DLL（sqldrivers 那类）
        extra_plugin = "qsqlite.dll" if common.IS_WINDOWS else "libqsqlite.so"

        def add_extra(tree):
            os.makedirs(os.path.join(tree, "sqldrivers"), exist_ok=True)
            shutil.copyfile(os.path.join(tree, core_library.replace("/", os.sep)),
                            os.path.join(tree, "sqldrivers", extra_plugin))
        probe("extra-file", add_extra, extra_plugin, "counter-evidence 6: drop an extra sqldrivers/%s in" % extra_plugin)
        # 反证⑦：删掉运行时的标准库（版本身份与隔离性都在 pth/zip 上）
        stdlib_member = python_embed.package_runtime_paths()[1]
        probe("version-swap", lambda tree: os.remove(os.path.join(tree, stdlib_member.replace("/", os.sep))),
              os.path.basename(stdlib_member), "counter-evidence 7: delete %s" % stdlib_member)
        # 票 06 反证⑨：窗口路径判据在"那个 exe 跑不起来"时必须红（踩掉无头平台插件）
        tree = fresh("window-path-no-plugin")
        os.remove(os.path.join(tree, offscreen_plugin.replace("/", os.sep)))
        rc, more, _blob = check_window_path(tree)
        blob = "\n".join(more)
        note(rc == 2 and "offscreen" in blob,
             "counter-evidence 9: break %s => the window path criterion goes red and names offscreen (rc=%d)"
             % (offscreen_plugin, rc),
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
        # 票 06 反证⑩：README 的那一节少一条 ⇒ 红并点名那一项。
        #   那一节的来源是**这个二进制自己**报的菜单清单，所以这里删的正是判据要读的那一行。
        tree = fresh("readme-walkthrough")
        language = common.package_languages()[0]
        actions, more = packaged_actions(tree, language)
        if not actions:
            note(False, "counter-evidence 10: cannot read the menu listing reported by %s" % common.GUI_PACKAGE_NAME,
                 " | ".join(more)[:240])
        else:
            strip_walkthrough_bullet(tree, actions[-1]["label"])
            rc, more = check_readme_walkthrough(tree, language, actions=actions)
            blob = "\n".join(more)
            note(rc == 2 and actions[-1]["label"] in blob,
                 "counter-evidence 10: delete the entry %r from that README section => red and names it (rc=%d)"
                 % (actions[-1]["label"], rc),
                 " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
            rc, more = check_readme_walkthrough(root, language, actions=actions)
            note(rc == 0, "positive control of counter-evidence 10: the untouched section is verbatim identical to the menu (rc=%d)" % rc,
                 " | ".join(more)[:240])
        # 票 07 反证⑪：把数据根里 `config` 那一格堵住（放一个同名文件）⇒ 宿主写不了它那份端口
        #   文件、起不来 ⇒ 那条判据必须红。
        #   为什么这一处只由那条判据看得见：`config` 是运行期目录，它**不进**文件集合那一张表
        #   （见 check_tree_matches_manifest 的 RUNTIME_DIRS），所以这条读数是"宿主能不能在**这份**
        #   数据根上活下来"，不是"包里多了一个文件"。
        #   （注意"把 config/ 目录整个去掉"**不是**反证：产品自己会建它 —— 实测过，它照旧绿。）
        tree = fresh("host-without-a-writable-data-root")
        with io.open(os.path.join(tree, "config"), "w", encoding="utf-8", newline="\n") as h:
            h.write("not a directory\n")
        rc, more = check_the_windowless_host_in_a_purified_env(tree)
        blob = "\n".join(more)
        note(rc == 2 and PORT_PUBLISHED_FILE in blob,
             "counter-evidence 11: block the config slot of the data root => the windowless host criterion goes red and names %s (rc=%d)"
             % (PORT_PUBLISHED_FILE, rc),
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:300])
        # 反证⑧：改一个**不影响判据**的东西 ⇒ 必须仍然绿（否则判据在乱红）
        def harmless(tree):
            with io.open(os.path.join(tree, "README.txt"), "a", encoding="utf-8", newline="\n") as h:
                h.write("\n(an irrelevant comment: this line takes no part in any criterion)\n")
        tree = fresh("harmless")
        harmless(tree)
        rc, lines, _manifest = check_tree(tree, closure=False, needles=needles)
        blob = "\n".join(lines)
        note(rc == 2 and "README.txt" in blob,
             "counter-evidence 8: change a **content** (README) without touching the manifest => the sha256 of the manifest has to catch it (rc=%d)" % rc,
             " | ".join(line for line in lines if line.startswith("[FAIL]"))[:200])
    finally:
        shutil.rmtree(base, ignore_errors=True)
    if failures:
        print("[FAIL] %d self-proofs do not hold: %s" % (len(failures), "; ".join(failures)))
        return 1
    print("[OK] self-proof: the positive control and all 11 counter-evidence cases hold (plus two controls: an edited README has to be caught / the deleted entry has to turn green once restored)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="the portable package criteria (tickets 06/09/10)")
    parser.add_argument("--root", required=True, help="an unpacked package tree")
    parser.add_argument("--no-closure", action="store_true", help="skip the import table closure")
    parser.add_argument("--self-test", action="store_true", help="run every counter-evidence case on a copy")
    parser.add_argument("--quiet", action="store_true", help="only speak up on [FAIL]")
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test(args.root)
    rc, lines, _manifest = check_tree(args.root, closure=not args.no_closure)
    for line in lines:
        if args.quiet and line.startswith("[INFO]"):
            continue
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())