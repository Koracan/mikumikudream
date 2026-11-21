#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""判一棵解开的便携包树是不是"解压即用"的包：清单对账、必需项与禁令，以及运行包内程序后的各项判据。

--root 判整棵树，--self-test 在副本上逐条做反证。

用法：
    <python> tools/check_portable.py --root <解开的包树>
    <python> tools/check_portable.py --root <树> --no-closure     # 跳过导入表闭包
    <python> tools/check_portable.py --root <树> --self-test      # 在副本上做每条反证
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
import deploy_pyside6      # noqa: E402
import deploy_qt           # noqa: E402
import portable_common as common
import python_embed        # noqa: E402
import verify_qt           # noqa: E402

# 判据与打包入口只从 check_portable 读这些名字，这里是唯一的转出点。
from check_portable_tree import (
    BAKED_HOME_RE, NOT_A_PATH, declared_python_root, local_needles,
    check_manifest, check_tree_matches_manifest, check_required, PLUGIN_DIRS,
    is_qt_debug_binary, check_forbidden, check_no_machine_paths, check_licenses
)
from check_portable_stub import (
    STUB_EXE_NAME, STUB_LINE_PREFIX, STUB_MARKER_NAME, STUB_TIMEOUT, check_the_stub_interpreter, stub_path
)
from check_portable_window import (
    WINDOW_PATH_ENTRY, WINDOW_PATH_STRAY_ARGUMENT, WINDOW_PATH_MODEL, WINDOW_PATH_MOTION,
    WINDOW_PATH_PROJECT, WINDOW_PATH_TIMEOUT, FIXTURES_DIR, MENU_CELL,
    fixture_facts, model_facts, run_in_the_package, run_window_script,
    window_path_script, read_the_menu_table, packaged_actions, check_menu_wiring, check_window_path,
    check_window_path_entry_name, catalog_rows, CATALOG_MENU_KEYS, the_suffix_of,
    check_catalog_keys, check_the_capability_table, check_the_bindings, BINDINGS_LINE_PREFIX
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
    "BAKED_HOME_RE", "BINDINGS_LINE_PREFIX", "CATALOG_MENU_KEYS", "DATA_ROOT_LINE_RE", "FIXTURES_DIR", "HOST_PATH_TIMEOUT",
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
    "check_the_bindings", "check_the_capability_table", "check_text_files",
    "STUB_EXE_NAME", "STUB_LINE_PREFIX", "STUB_MARKER_NAME", "STUB_TIMEOUT", "check_the_stub_interpreter", "stub_path",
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
    """每行以 [OK]/[FAIL] 开头。-> (rc, [行], manifest 或 None)。"""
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
                  lambda: check_the_stub_interpreter(root),
                  lambda: deploy_pyside6.check_package(root),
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
    rc, more = check_the_bindings(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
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
    rc, more = check_the_windowless_host_in_a_purified_env(root)
    lines += more
    if rc != 0:
        return rc, lines, manifest
    return 0, lines, manifest


def strip_walkthrough_bullet(tree, label):
    path = os.path.join(tree, common.README_NAME)
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    kept = [line for line in lines
            if not line.startswith(common.README_WALKTHROUGH_PREFIX + label)]
    if len(kept) == len(lines):
        raise AssertionError("README has no entry %r (the counter-evidence did not delete anything)" % label)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(kept) + "\n")


def self_test(root, needles=None):
    """在副本上逐条做反证，每条都必须红，返回 rc。"""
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

        platform_plugin = [rel for rel in deploy_qt.whitelist_paths()
                           if "platforms/" in rel and "offscreen" not in rel][0]
        probe("missing-dll", lambda tree: os.remove(
            os.path.join(tree, platform_plugin.replace("/", os.sep))), platform_plugin,
            "counter-evidence 1: delete %s" % platform_plugin)
        offscreen_plugin = [rel for rel in deploy_qt.whitelist_paths() if "offscreen" in rel][0]
        core_library = common.QT_LIBRARY_WHITELIST[1]
        probe("missing-core", lambda tree: os.remove(os.path.join(tree, core_library.replace("/", os.sep))),
              os.path.basename(core_library), "counter-evidence 1b: delete %s" % core_library)
        needle = (needles or local_needles())[0]

        def inject(tree):
            """写入绝对路径后必须同步清单里的大小与 sha256，否则先卡在大小那条判据上。"""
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
        runtime_first = python_embed.package_runtime_paths()[0]
        runtime_renamed = "python313.dll" if common.IS_WINDOWS else "libpython313.so.9"

        def rename_dll(tree):
            os.replace(os.path.join(tree, runtime_first.replace("/", os.sep)),
                       os.path.join(tree, os.path.dirname(runtime_first.replace("/", os.sep)) or tree,
                                    runtime_renamed))
        probe("renamed-dll", rename_dll, os.path.basename(runtime_first),
              "counter-evidence 3: rename %s" % runtime_first)
        def flip(tree):
            path = os.path.join(tree, core_library.replace("/", os.sep))
            with open(path, "r+b") as handle:
                handle.seek(1024)
                byte = handle.read(1)
                handle.seek(1024)
                handle.write(bytes([byte[0] ^ 0xFF]))
        probe("flipped-byte", flip, "sha256", "counter-evidence 4: change one byte")
        def drop_notices(tree):
            path = os.path.join(tree, "licenses", "THIRD_PARTY_NOTICES")
            with io.open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace("Qt", "Qx"))
        probe("drop-notices", drop_notices, "THIRD_PARTY_NOTICES", "counter-evidence 5: change the Qt entry in the notices")
        extra_plugin = "qsqlite.dll" if common.IS_WINDOWS else "libqsqlite.so"

        def add_extra(tree):
            os.makedirs(os.path.join(tree, "sqldrivers"), exist_ok=True)
            shutil.copyfile(os.path.join(tree, core_library.replace("/", os.sep)),
                            os.path.join(tree, "sqldrivers", extra_plugin))
        probe("extra-file", add_extra, extra_plugin, "counter-evidence 6: drop an extra sqldrivers/%s in" % extra_plugin)
        stdlib_member = python_embed.package_runtime_paths()[1]
        probe("version-swap", lambda tree: os.remove(os.path.join(tree, stdlib_member.replace("/", os.sep))),
              os.path.basename(stdlib_member), "counter-evidence 7: delete %s" % stdlib_member)

        def rewrite(tree, rel, body):
            """改写副本里的一个文件，并把清单里的 size 与 sha256 同步：静态判据全过，只有真跑才看得见。"""
            target = os.path.join(tree, rel.replace("/", os.sep))
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(body)
            manifest_file = os.path.join(tree, common.MANIFEST_NAME)
            manifest = common.read_json(manifest_file)
            for entry in manifest["files"]:
                if entry["path"] == rel:
                    entry["size"] = os.path.getsize(target)
                    entry["sha256"] = common.sha256_file(target)
            common.write_json(manifest_file, manifest)

        def raise_on_import(tree):
            rel = "%s/%s/PySide6/__init__.py" % (python_embed.PYTHON_DIR_NAME, python_embed.SITE_PACKAGES_REL)
            with io.open(os.path.join(tree, rel.replace("/", os.sep)), encoding="utf-8", errors="replace") as handle:
                body = handle.read()
            rewrite(tree, rel, body + "\nraise ImportError('this binding no longer imports')\n")
        probe("broken-binding", raise_on_import, "PySide6",
              "counter-evidence 12: make the packaged PySide6/__init__.py raise on import")

        def only_the_dll_directory(tree):
            """sitecustomize 退回只管 DLL 目录的那一版：包还是能 import 绑定，缺的只是对用户站的隔离。"""
            rewrite(tree, "%s/%s" % (python_embed.PYTHON_DIR_NAME, python_embed.SITECUSTOMIZE_NAME),
                    ("import os\n"
                     "\n"
                     "PACKAGE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
                     "\n"
                     "if os.path.isdir(PACKAGE_ROOT):\n"
                     "    os.add_dll_directory(PACKAGE_ROOT)\n"))
        probe("user-site-leak", only_the_dll_directory, STUB_MARKER_NAME,
              "counter-evidence 13: ship a sitecustomize that only adds the DLL directory => the stub imports the "
              "marker module planted in a user site-packages")
        tree = fresh("window-path-no-plugin")
        os.remove(os.path.join(tree, offscreen_plugin.replace("/", os.sep)))
        rc, more, _blob = check_window_path(tree)
        blob = "\n".join(more)
        note(rc == 2 and "offscreen" in blob,
             "counter-evidence 9: break %s => the window path criterion goes red and names offscreen (rc=%d)"
             % (offscreen_plugin, rc),
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:240])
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
        # config 是运行期目录、不进文件清单；删掉整个目录不算反证，产品会重建它。
        tree = fresh("host-without-a-writable-data-root")
        with io.open(os.path.join(tree, "config"), "w", encoding="utf-8", newline="\n") as h:
            h.write("not a directory\n")
        rc, more = check_the_windowless_host_in_a_purified_env(tree)
        blob = "\n".join(more)
        note(rc == 2 and PORT_PUBLISHED_FILE in blob,
             "counter-evidence 11: block the config slot of the data root => the windowless host criterion goes red and names %s (rc=%d)"
             % (PORT_PUBLISHED_FILE, rc),
             " | ".join(line for line in more if line.startswith("[FAIL]"))[:300])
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