#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令产出便携归档：组装、判据、打包。

用法：

    <python> tools/portable/pack_portable.py                       # 组装 + 判 + 打 zip
    <python> tools/portable/pack_portable.py --stage-only          # 只组装
    <python> tools/portable/pack_portable.py --from-stage          # 只判 + 打 zip
    <python> tools/portable/pack_portable.py --print-info
"""
import argparse
import datetime
import io
import json
import os
import shutil
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from tools.package_docs import api_doc_internal
from tools.portable import check_portable
from tools.package_docs import control_port_doc
from tools.runtime import deploy_crt
from tools.runtime import deploy_pyside6
from tools.runtime import deploy_qt
from tools.portable import portable_common as common
from tools.runtime import pyside6_wheels
from tools.runtime import python_embed
from tools.package_docs import readme_doc
from tools.package_docs import skill_doc
from tools.runtime import verify_pyside6
from tools.runtime import verify_qt

DEFAULT_EXE_DIR = os.path.join("build", "portable-build")
DEFAULT_DIST = os.path.join("build", "dist")
EXE_DIR_ENV = "MMDM_PACK_EXE_DIR"


class PackUnavailable(Exception):
    """缺构建产物 / 缺 Qt / 缺运行时归档时抛出。"""


def package_name(version):
    return "MikuMikuDream-%s-%s-portable" % (version, common.PACKAGE_PLATFORM)


def exe_dir_path(explicit=None, root=common.REPO_ROOT):
    declared = explicit or os.environ.get(EXE_DIR_ENV)
    if declared:
        return os.path.abspath(declared)
    return os.path.join(root, DEFAULT_EXE_DIR.replace("/", os.sep))


def find_exes(exe_dir):
    """返回 ({包内名: 绝对路径}, [缺失的名字])。"""
    found, missing = {}, []
    for build_name, package_name_ in common.EXE_MAP:
        path = os.path.join(exe_dir, build_name)
        if os.path.isfile(path):
            found[package_name_] = path
        else:
            missing.append(build_name)
    return found, missing


def run_library_dirs(qt_root=None, python_prefix=None):
    if common.IS_WINDOWS:
        return [os.path.join(qt_root, "bin")] if qt_root else []
    dirs = [os.path.join(qt_root, "lib")] if qt_root else []
    prefix = python_prefix or python_embed.require()
    dirs.append(os.path.join(prefix, "lib"))
    return dirs


def with_library_env(env, dirs):
    if not dirs:
        return env
    joined = os.pathsep.join(os.path.abspath(directory) for directory in dirs)
    if common.IS_WINDOWS:
        env["PATH"] = joined + os.pathsep + env.get("PATH", "")
    else:
        env["LD_LIBRARY_PATH"] = joined
    return env


def check_portable_build(exe_dir, cli_path, library_dirs=()):
    try:
        proc = subprocess.run([cli_path, "--python-info"], capture_output=True, text=True,
                              env=with_library_env(dict(os.environ), library_dirs),
                              encoding="utf-8", errors="replace", timeout=180)
    except (OSError, subprocess.SubprocessError) as exc:
        return 2, ["[FAIL] cannot run %s --python-info: %s" % (cli_path, exc)]
    blob = (proc.stdout or "") + (proc.stderr or "")
    baked = None
    for line in blob.splitlines():
        if line.startswith("[INFO] baked MMDM_PYTHON_HOME:"):
            baked = line.split(":", 1)[1].strip()
    if baked is None:
        return 2, ["[FAIL] the output of %s --python-info has no baked MMDM_PYTHON_HOME line: %s"
                   % (cli_path, blob.strip().replace("\n", " | "))]
    if baked != "(undefined)":
        return 2, ["[FAIL] this is not a **portable build** exe: it has the compile-time home baked in = %s" % baked,
                   "[FAIL]   a released package must not hold build machine absolute paths (user story 13) => build it with mise run pack",
                   "[FAIL]   (it sets MMDM_BUILD_DIR=build\\portable-build and MMDM_PORTABLE_BUILD=ON)"]
    return 0, ["[OK] portable build confirmed: the baked MMDM_PYTHON_HOME of %s is empty (no absolute path is baked in)"
               % os.path.basename(cli_path)]


def qt_source_offer_text(qt_version, whitelist):
    files = "\n".join("  %s" % rel for rel in whitelist if not rel.startswith("qml/"))
    modules = "\n".join("  qml/%s/（整份模块：qmldir、它的 .qml 与它的插件）" % module
                        for module in common.QT_QML_MODULES)
    return """Qt 源码获取途径与许可声明（LGPLv3 的义务）
%s

本包**随包分发** Qt %s 的动态链接库（qtbase：Qt6Core / Qt6Gui / Qt6Widgets / Qt6Network / Qt6OpenGL
与若干插件；qtdeclarative：Qt6Qml 一族、Qt6Quick、Qt6QuickTemplates2、Qt6QuickControls2 一族）以及
窗口 import 的那些 QML 模块目录（qml/：qmldir、.qml 与模块插件）。随包分发 DLL 正是触发 LGPLv3
源码传递义务的那个动作 —— 不是因为"我们改过 Qt"。

一、你可以替换这些库
  包内的 Qt DLL 与插件就是普通文件（见下面的清单）。把同名文件换成你自己编译的那一份即可，
  不需要重新链接本程序。清单同时记在 manifest.json 的 qt 一节里（含每个文件的 sha256）。

二、源码在哪拿
  Qt %s 的源码由 Qt 官方发布：
    https://download.qt.io/official_releases/qt/  （按版本目录找每个模块的 everywhere-src 源码包）
    https://code.qt.io/cgit/qt/qtbase.git          （git：tag v%s，Qt6Core/Gui/Widgets/Network/OpenGL）
    https://code.qt.io/cgit/qt/qtdeclarative.git   （git：同一个 tag，Qt6Qml/Quick 与 Controls2 一族）
  随包分发的模块只有 qtbase 与 qtdeclarative 两份，只需要它们的源码；官方源码包发布页同时公布
  每一份的 sha256（下载后请自行核对：本包不复制官方发布页的哈希，避免转抄出错）。
  构建期另装 qtshadertools 取它的 qsb，那一份不进包。

三、我们只用了 qtbase 与 qtdeclarative（没有 GPL-only 模块）
  * 怎么核对：本包只包含下面这些 Qt 文件；tools/runtime/verify_qt.py 的 QT_ARCHIVES 与 QT_MODULES 是
    ["qtbase", "qtdeclarative"] 与 ["qtshadertools"]，那是"装了什么"的唯一判据（顶层 CMakeLists.txt 在
    configure 阶段把它当硬判据）；qtshadertools 只在构建期用，包里没有它的任何文件；
    每个 QML 模块的 qmldir 与插件也在那份 pin 的文件清单里。
%s

四、本包里的 Qt 文件（全部）
%s

  QML 模块（整份目录收）：
%s

五、Qt 许可正文
  licenses/Qt-LGPL-3.0.txt、licenses/Qt-GPL-3.0.txt（与 qtbase %s 源码里那一份逐字节相同，
  licenses/README.md 记了来源 URL 与 sha256）。

六、Python 绑定：PySide6 与 shiboken6（同为 LGPL-3.0-only，源码获取途径同上）
  包内 site-packages（python/ 下那一格）里的 PySide6 与 shiboken6 是 Qt for Python 的官方 wheel，
  按 LGPL-3.0-only 分发；正文即 licenses/Qt-LGPL-3.0.txt。它们的源码在：
    https://code.qt.io/cgit/pyside/pyside-setup.git   （git：tag v%s，PySide6 与 shiboken6 同一个 tag）
    https://download.qt.io/official_releases/QtForPython/  （按版本目录找源码包）
  这两份 wheel 逐字节可查：包内 manifest.json 的 pyside6 一节记了每个随包文件的 sha256，
  tools/runtime/pyside6_wheels.py 记了 wheel 本身的 sha256。wheel 自带的 Qt 副本（共享库 / 插件 / QML /
  翻译）不进包：包里的 Qt 只有上面第四节列的那一份；删掉哪些、为什么，记在 manifest.json 的
  pyside6.dropped 与 tools/runtime/deploy_pyside6.py 的 PYSIDE6_DROPPED。
  这两件与 Qt 一样是可替换的普通文件：把包内 site-packages 下同名文件换成自己编译的那份即可。
""" % ("=" * 40, qt_version, qt_version, qt_version,
       "  * 未使用 SQL / 任何 GPL-only 模块；白名单之外的东西一律不收（有判据）。",
       files, modules, qt_version, qt_version)


def wheel_license(source, prefix):
    """site:<项目>/<dist-info 里的相对路径>：从已装的 wheel 元数据里取那份许可正文。"""
    project, _, rel = source.partition("/")
    site = verify_pyside6.site_packages(prefix) if prefix else ""
    found = verify_pyside6.dist_info_dirs(site, project) if site else []
    if not found:
        return None
    path = os.path.join(found[0], rel.replace("/", os.sep))
    return path if os.path.isfile(path) else None


def metadata_fields(dist_info):
    """dist-info 的 METADATA 里那些一行一个的字段 -> {"License": ..., "Version": ...}。"""
    fields = {}
    path = os.path.join(dist_info, "METADATA")
    if not os.path.isfile(path):
        return fields
    with io.open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            key, sep, value = line.partition(":")
            if not sep or line.startswith((" ", "\t")):
                continue
            fields.setdefault(key.strip(), value.strip())
    return fields


def binding_license_text(project, prefix):
    """本平台的绑定许可记录：轮子自带的 METADATA 说什么就是什么，正文另有随包的全文。

    manylinux 的 wheel 不带任何许可文件，所以这份记录写的是它自己声明的许可表达式，指向包里那份 LGPL-3.0 全文，
    以及这份 wheel 的字节身份（随包清单里也有）。-> (正文 或 None, 为什么)。
    """
    site = verify_pyside6.site_packages(prefix) if prefix else ""
    found = verify_pyside6.dist_info_dirs(site, project) if site else []
    if not found:
        return None, ("the installed bindings have no %s-*.dist-info in %s, so their license cannot be read:"
                      " install the pinned wheels with mise run fetch_pyside6" % (project, site or "(no prefix)"))
    fields = metadata_fields(found[0])
    declared = fields.get("License-Expression") or fields.get("License") or ""
    if not declared:
        return None, ("%s/METADATA declares no license (neither License-Expression nor License), so the package"
                      " cannot say under what terms it carries the bindings" % os.path.basename(found[0]))
    wheels = {record["project"]: record for record in pyside6_wheels.records()[0]}
    wheel = wheels.get(project, {})
    lines = [
        "%s %s" % (fields.get("Name", project), fields.get("Version", verify_pyside6.PIN)),
        "",
        "License (as this wheel's own METADATA declares it):",
        "    %s" % declared,
        "",
        "The full text of the LGPL-3.0 ships with this package as licenses/Qt-LGPL-3.0.txt, and the notices that",
        "name this component are in licenses/THIRD_PARTY_NOTICES. Qt for Python is also available under a",
        "commercial license from The Qt Company; this package ships it under the terms above.",
        "",
        "The wheel this installation came from (its bytes are pinned in tools/runtime/pyside6_wheels.py and",
        "its every shipped file is listed in manifest.json):",
        "    %s" % (wheel.get("filename") or "(the wheel directory of this build machine)"),
        "    sha256 %s" % (wheel.get("sha256") or "(not recorded)"),
        "    source %s" % (fields.get("Home-page") or fields.get("Project-URL") or
                         "https://pypi.org/project/%s/" % project),
    ]
    return "\n".join(lines) + "\n", ""


def copy_licenses(stage, archive, prefix=None):
    """返回 (rc, [行], [记录])；CPython 的 LICENSE.txt 从归档原样取，wheel 的那两份从已装的元数据取。"""
    lines, records = [], []
    python_member = python_embed.license_member(archive)
    python_license = os.path.join(stage, common.PYTHON_DIR, "LICENSE.txt")
    for rel, source in common.LICENSE_ENTRIES:
        target = os.path.join(stage, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        if source.startswith("repo:"):
            path = os.path.join(common.REPO_ROOT, source.split(":", 1)[1].replace("/", os.sep))
            if not os.path.isfile(path):
                return 2, lines + ["[FAIL] the repository has no %s (a license has to ship with the package)" % path], records
            shutil.copyfile(path, target)
            lines.append("[INFO]   %s <- %s" % (rel, source))
        elif source.startswith("site:"):
            path = wheel_license(source.split(":", 1)[1], prefix)
            if path is None:
                return 2, lines + ["[FAIL] the installed bindings have no %s (a released package has to ship the license "
                                   "texts of what it carries): install the pinned wheels with mise run fetch_pyside6"
                                   % source.split(":", 1)[1]], records
            shutil.copyfile(path, target)
            lines.append("[INFO]   %s <- <%s>" % (rel, source))
        elif source.startswith("python:"):
            member = source.split(":", 1)[1]
            if python_member is None:
                return 2, lines + ["[FAIL] the runtime source has no %s (keeping it is a condition of PSF-2.0; on this "
                                   "platform that file is %s/lib/pythonX.Y/LICENSE.txt)" % (member, common.PYTHON_DIR)], records
            if not os.path.isfile(python_license):
                return 2, lines + ["[FAIL] %s is not in the staging directory (the runtime step should already have put it there)"
                                   % python_license], records
            shutil.copyfile(python_license, target)
            lines.append("[INFO]   %s <- python/%s (copied as it is, not copied a second time)" % (rel, python_member))
        elif source.startswith("generated:"):
            key = source.split(":", 1)[1]
            if key == "qt-source-offer":
                continue
            project = {"pyside6-license": "PySide6-Essentials",
                       "shiboken6-license": "shiboken6"}.get(key)
            if project is None:
                return 2, lines + ["[FAIL] the license table names the generated record %r and no rule writes it"
                                   % key], records
            text, why = binding_license_text(project, prefix)
            if text is None:
                return 2, lines + ["[FAIL] " + why], records
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            lines.append("[INFO]   %s <- %s (from the wheel's own METADATA)" % (rel, source))
        else:
            continue
        records.append({"path": rel, "source": source, "sha256": common.sha256_file(target),
                        "size": os.path.getsize(target)})
    return 0, lines, records


def qt_bin(qt_root):
    return run_library_dirs(qt_root)


def api_exit(exe, library_dirs=None, timeout=300):
    """从刚构建出来的窗口程序读 --api-json；随包那几份文档都出自这同一次出口。

    返回 (payload 或 None, [行])。
    """
    work, tried = common.work_dir_outside(common.REPO_ROOT)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the repository (reading the exit means running that exe there): %s"
                     % "; ".join(tried)]
    env = with_library_env(common.purified_env(), library_dirs or ())
    try:
        try:
            proc = subprocess.run([exe, "--api-json"], cwd=work, env=env,
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --api-json: %s" % (exe, exc)]
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            return None, ["[FAIL] %s --api-json will not run (rc=%d): %s"
                         % (os.path.basename(exe), proc.returncode, blob.strip().replace("\n", " | ")[:400])]
        try:
            payload = json.loads(proc.stdout)
        except ValueError as exc:
            return None, ["[FAIL] the output of %s --api-json is not JSON: %s" % (os.path.basename(exe), exc)]
        return payload, ["[OK] the machine-readable exit of the window program: %s --api-json (schema %s, %d operators,"
                         " %d module block(s), which can only be the %r block)"
                         % (os.path.basename(exe), payload.get("schema"), len(payload.get("operators") or []),
                            len([key for key in (common.api_doc.API_DOC_MODULE_KEY,) if key in payload]),
                            common.api_doc.API_DOC_MODULE_KEY)]
    finally:
        shutil.rmtree(work, ignore_errors=True)
def python_stub_exit(exe, library_dirs=None, timeout=300):
    """从刚构建出来的窗口程序读 stub 形态的 mmdm.ops：包里那份就是这个程序打印的这些字节。-> (text 或 None, [行])"""
    work, tried = common.work_dir_outside(common.REPO_ROOT)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the repository (reading the stub means running that exe there): %s" % "; ".join(tried)]
    env = with_library_env(common.purified_env(), library_dirs or ())
    try:
        try:
            proc = subprocess.run([exe, "--python-stub"], cwd=work, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout)
        except (OSError, subprocess.SubprocessError) as exc:
            return None, ["[FAIL] cannot run %s --python-stub: %s" % (exe, exc)]
        if proc.returncode != 0:
            blob = (proc.stdout or "") + (proc.stderr or "")
            return None, ["[FAIL] %s --python-stub will not run (rc=%d): %s"
                          % (os.path.basename(exe), proc.returncode, blob.strip().replace("\n", " | ")[:400])]
        text = proc.stdout or ""
        return text, ["[OK] the stub of mmdm.ops out of the window program: %s --python-stub (%d definition(s))"
                      % (os.path.basename(exe), common.stub_definitions(text))]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def write_staging_attributes(stage_root, lines):
    """行尾规则写在暂存树旁边；那份规则文件不进包，也不进清单。"""
    os.makedirs(stage_root, exist_ok=True)
    path = os.path.join(stage_root, common.STAGING_ATTRIBUTES_NAME)
    with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("# 渲染出来的包内文本（%s 等）必须**确定行尾**：它们的 sha256 记在 manifest.json 里，\n"
                 "# 而逐字节可复现要求同一份内容在任何机器上打出同一个包）。\n"
                 "# 规则住在这棵树旁边；不做仓库根通配。\n"
                 "%s\n" % (common.api_doc.API_DOC_DIR, common.STAGING_ATTRIBUTES_RULE))
    lines.append("[INFO] the line-ending rule of the staging root: %s (%s)"
                 % (path, common.STAGING_ATTRIBUTES_RULE))


def copy_shipped_text_files(stage, lines):
    """按字节搬的文本要在读菜单清单之前就位，否则 tr() 会回落成 key。"""
    rc = 0
    for entry in common.PACKAGE_TEXT_FILES:
        if not entry["origin"].startswith("repo:"):
            continue
        rel = entry["path"]
        source = os.path.join(common.REPO_ROOT, entry["origin"].split(":", 1)[1].replace("/", os.sep))
        if not os.path.isfile(source):
            lines.append("[FAIL] the repository has no %s (it has to ship with the package)" % source)
            rc = 2
            continue
        target = os.path.join(stage, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        #   copy2 保住 shim 的可执行位，那是它能跑起来的前提。
        shutil.copy2(source, target)
        lines.append("[INFO] %s <- %s (copied as it is, before the menu listing is read)" % (rel, entry["origin"]))
    return rc


def place_text_files(stage, stage_root, exe, lines, library_dirs=None, stub_exe=None):
    """几份文档出自同一次读出口、同一趟产出，指针才不会指向别的文档。

    返回 (rc, [行], 记录)。
    """
    records = []
    payload = None
    doc_text = None
    for entry in common.PACKAGE_TEXT_FILES:
        rel = entry["path"]
        target = os.path.join(stage, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        origin = entry["origin"]
        if origin == "generated:" + common.api_doc.GENERATED_API_JSON_DOC:
            if payload is None:
                payload, more = api_exit(exe, library_dirs)
                lines += more
                if payload is None:
                    return 2, lines, records
            doc_text = common.api_doc.api_doc_text(payload)
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(doc_text)
            lines.append("[INFO] %s <- generated:%s (%d bytes; the rendered result of that registry exit)"
                         % (rel, common.api_doc.GENERATED_API_JSON_DOC, len(doc_text.encode("utf-8"))))
        elif origin == "generated:" + api_doc_internal.GENERATED_API_JSON_INTERNAL_DOC:
            if payload is None:
                payload, more = api_exit(exe, library_dirs)
                lines += more
                if payload is None:
                    return 2, lines, records
            text = api_doc_internal.api_doc_internal_text(payload)
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            lines.append("[INFO] %s <- generated:%s (%d bytes; the same pass and the same export as %s,"
                         " the same renderer with the internal half as its filter)"
                         % (rel, api_doc_internal.GENERATED_API_JSON_INTERNAL_DOC,
                            len(text.encode("utf-8")), common.api_doc.API_DOC_PATH))
        elif origin == "generated:" + skill_doc.GENERATED_SKILL_DOC:
            if payload is None:
                payload, more = api_exit(exe, library_dirs)
                lines += more
                if payload is None:
                    return 2, lines, records
            if doc_text is None:
                doc_text = common.api_doc.api_doc_text(payload)
            try:
                text = skill_doc.skill_doc_text(payload, doc_text)
            except ValueError as exc:
                return 2, lines + ["[FAIL] %s" % exc], records
            problems = skill_doc.skill_doc_problems(payload, doc_text, text)
            if problems:
                return 2, lines + ["[FAIL] " + problem for problem in problems], records
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            lines.append("[INFO] %s <- generated:%s (%d bytes; the same pass and the same export as %s, "
                         "%d pointers, every range starting on that section's own heading)"
                         % (rel, skill_doc.GENERATED_SKILL_DOC, len(text.encode("utf-8")),
                            common.api_doc.API_DOC_PATH, len(skill_doc.skill_pointers(text))))
        elif origin == "generated:" + control_port_doc.GENERATED_CONTROL_PORT_DOC:
            if payload is None:
                payload, more = api_exit(exe, library_dirs)
                lines += more
                if payload is None:
                    return 2, lines, records
            text = control_port_doc.control_port_doc_text(payload)
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
            lines.append("[INFO] %s <- generated:%s (%d bytes; the same pass and the same export as %s and %s)"
                         % (rel, control_port_doc.GENERATED_CONTROL_PORT_DOC, len(text.encode("utf-8")),
                            common.api_doc.API_DOC_PATH, skill_doc.SKILL_DOC_PATH))
        elif origin == "generated:readme":
            if not os.path.isfile(target):
                return 2, lines + ["[FAIL] %s should be in the package but is not (the assemble step did not render it)" % rel], records
            lines.append("[INFO] %s <- generated:readme (the language copy; assemble already rendered it)" % rel)
        elif origin.startswith("repo:"):
            source = os.path.join(common.REPO_ROOT, origin.split(":", 1)[1].replace("/", os.sep))
            if not os.path.isfile(source):
                return 2, lines + ["[FAIL] the repository has no %s (it has to ship with the package)" % source], records
            if not os.path.isfile(target):
                return 2, lines + ["[FAIL] %s should be in the package but is not (copy_shipped_text_files did not bring it in)"
                   % rel], records
            if common.sha256_file(target) != common.sha256_file(source):
                return 2, lines + ["[FAIL] the copy of %s in the package is not the same bytes as the one in the repository" % rel], records
            lines.append("[INFO] %s <- %s (copied as it is, bytes already checked)" % (rel, origin))
        else:
            return 2, lines + ["[FAIL] unknown placement %r (the origin of PACKAGE_TEXT_FILES only knows generated:api-json, "
                               "generated:api-json-internal, generated:skill, generated:control-port, generated:readme and repo:*)"
                               % origin], records
        records.append({"path": rel, "origin": origin, "sha256": common.sha256_file(target),
                        "size": os.path.getsize(target), "component": entry["component"]})
    stub_text, more = python_stub_exit(stub_exe or exe, library_dirs)
    lines += more
    if stub_text is None:
        return 2, lines, records
    stub_path = os.path.join(stage, common.OPS_STUB_PATH.replace("/", os.sep))
    os.makedirs(os.path.dirname(stub_path), exist_ok=True)
    with io.open(stub_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(stub_text)
    lines.append("[INFO] %s <- generated:ops-stub (%d bytes; the generator that built the module at start-up, printed in its stub form: %d definition(s))"
                 % (common.OPS_STUB_PATH, len(stub_text.encode("utf-8")), common.stub_definitions(stub_text)))
    records.append({"path": common.OPS_STUB_PATH, "origin": "generated:ops-stub",
                    "sha256": common.sha256_file(stub_path), "size": os.path.getsize(stub_path),
                    "component": "app", "why": common.OPS_STUB_WHY})
    typed_path = os.path.join(stage, common.PY_TYPED_PATH.replace("/", os.sep))
    with open(typed_path, "wb") as handle:
        handle.write(b"")
    lines.append("[INFO] %s <- generated:py-typed (%d bytes; an empty marker, so no line ending of it can vary with"
                 " the platform)" % (common.PY_TYPED_PATH, os.path.getsize(typed_path)))
    records.append({"path": common.PY_TYPED_PATH, "origin": "generated:py-typed",
                    "sha256": common.sha256_file(typed_path), "size": os.path.getsize(typed_path),
                    "component": "app", "why": common.PY_TYPED_WHY})
    write_staging_attributes(stage_root, lines)
    return 0, lines, records


def assemble(stage, exe_dir, qt_root=None, verbose=True, stage_root=None, library_dirs=()):
    """组装暂存目录；判据在 check_portable。返回 (rc, [行], manifest 或 None)。"""
    lines = []
    library_dirs = list(library_dirs) or run_library_dirs()
    version = common.project_version()
    if not version:
        return 2, ["[FAIL] cannot read project(... VERSION ...) out of the top-level CMakeLists.txt"], None
    exes, missing = find_exes(exe_dir)
    if missing:
        raise PackUnavailable(
            "[SKIP] the portable build products are not there: %s is missing %s -- packaging needs it.\n"
            "  paths searched: %s ($%s can override it)\n"
            "  fetch back with: mise run pack (it first builds once with MMDM_PORTABLE_BUILD=ON, then packages)\n"
            "  with only mmdm.exe and no mmdm_gui.exe it is almost always because MMDM_QT_ROOT was not set (the GUI target takes no part in the build)"
            % (exe_dir, ", ".join(missing), exe_dir, EXE_DIR_ENV))
    rc, more = check_portable_build(exe_dir, exes[common.CLI_PACKAGE_NAME],
                                    library_dirs=library_dirs)
    lines += more
    if rc != 0:
        return rc, lines, None
    archive_rc, archive = 0, None
    try:
        archive = python_embed.require()
    except (python_embed.PythonEmbedUnavailable, python_embed.PythonEmbedBroken) as exc:
        raise PackUnavailable("[SKIP] packaging needs the official embeddable CPython archive.\n  %s" % exc)
    archive_rc, more = python_embed.check_archive(archive)
    lines += more
    if archive_rc != 0:
        return archive_rc, lines, None

    if qt_root is None:
        try:
            qt_root = deploy_qt.require_qt()
        except deploy_qt.QtUnavailable as exc:
            raise PackUnavailable("[SKIP] packaging needs Qt (the GUI needs its runtime and plugins).\n  %s" % exc)
    qt_pin_rc, qt_blob = deploy_qt.qt_pin_check(qt_root)
    if qt_pin_rc != 0:
        return 2, lines + ["[FAIL] tools/runtime/verify_qt.py does not consider this Qt the pinned one (rc=%d): %s"
                           % (qt_pin_rc, qt_blob.strip().replace("\n", " | "))], None
    rc, more = deploy_qt.cli_is_qt_free(exes[common.CLI_PACKAGE_NAME], qt_root)
    lines += more
    if rc != 0:
        return rc, lines, None

    for package_name_, source in sorted(exes.items()):
        shutil.copy2(source, os.path.join(stage, package_name_))
        lines.append("[INFO] %s <- %s" % (package_name_, source))
    at_root, in_python = python_embed.stage_runtime(stage, archive)
    if at_root:
        lines.append("[INFO] the runtime libraries that go next to the exe: %s" % ", ".join(at_root))
    lines.append("[INFO] the runtime goes into %s/ as it is (the product looks for <exe dir>/%s at run time): %d files"
                 % (common.PYTHON_DIR, common.PYTHON_DIR, len(in_python)))
    pyside6_prefix = os.environ.get(verify_pyside6.PREFIX_ENV, "")
    if not pyside6_prefix:
        raise PackUnavailable(
            "[SKIP] packaging needs %s: the bindings the package ships are the ones installed in that prefix.\n"
            "  mise run pack sets it; mise run fetch_pyside6 puts the pinned wheels there\n"
            "  (tools/runtime/verify_pyside6.py names the version and the ABI)" % verify_pyside6.PREFIX_ENV)
    rc, more, pyside6_records = deploy_pyside6.collect(stage, pyside6_prefix, verbose=verbose)
    lines += more
    if rc != 0:
        return rc, lines, None
    # 交叉核对只问 GUI：CLI 按设计不链 Qt。包里的绑定也加载 Qt，所以它们算「包里的程序」：白名单收的每一份都得有人加载。
    binding_objects = deploy_pyside6.packaged_objects(pyside6_prefix)
    rc, more = deploy_qt.crosscheck(qt_root, exes[common.GUI_PACKAGE_NAME], extra_starts=binding_objects)
    lines += more
    if rc != 0:
        return rc, lines, None
    rc, more, qt_records = deploy_qt.collect(stage, qt_root, verbose=verbose)
    lines += more
    if rc != 0:
        return rc, lines, None
    rc, more, crt_records = deploy_crt.collect(stage, build_dir=exe_dir)
    if rc == 4:
        raise PackUnavailable("[SKIP] packaging needs the app-local VC++ runtime.\n  %s" % "\n  ".join(more))
    lines += more
    if rc != 0:
        return rc, lines, None
    rc, more = deploy_crt.dedupe_vcruntime(stage, prefer_dirs=("", common.PYTHON_DIR))
    lines += more
    if rc != 0:
        return rc, lines, None
    plugin_problems = common.plugin_directory_problems()
    if plugin_problems:
        return 2, lines + ["[FAIL] " + problem for problem in plugin_problems], None
    plugin_files = common.shipped_plugin_files()
    if not plugin_files:
        return 2, lines + ["[FAIL] there is no plugin to ship: %s holds not one file, so the package would carry the"
                           " plugin host and not a single plugin -- the people who receive it would see no row"
                           % os.path.join(common.REPO_ROOT, common.PLUGIN_DIR)], None
    lines.append("[INFO] the plugins that ship with the package (they go into %s/ next to the exe, one directory per"
                 " plugin, and the window loads them at start-up): %s, %d file(s)"
                 % (common.PLUGIN_DIR, ", ".join(common.shipped_plugin_directories()), len(plugin_files)))
    rc = copy_shipped_text_files(stage, lines)
    if rc != 0:
        return rc, lines, None
    rc, more, license_records = copy_licenses(stage, archive, prefix=pyside6_prefix)
    lines += more
    if rc != 0:
        return rc, lines, None
    offer = qt_source_offer_text(verify_qt.QT_VERSION, deploy_qt.whitelist_paths(qt_root))
    offer_path = os.path.join(stage, "licenses", "Qt-SOURCE-OFFER.txt")
    with io.open(offer_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(offer)
    problems = readme_doc.readme_problems()
    if problems:
        return 2, lines + problems, None
    languages = common.package_languages()
    lines.append("[INFO] the prose of the README comes out of %s/%s (one source per language, the first language's"
                 " has no suffix): %s"
                 % (readme_doc.PROSE_DIR_REL, readme_doc.PROSE_NAME,
                    ", ".join(readme_doc.prose_name(language, languages) for language in languages)))
    lines.append("[INFO] its walkthrough section walks these menu rows, in the order that source keeps them: %s"
                 % ", ".join(readme_doc.action_ids(languages[0], languages=languages)))
    lines.append("[INFO] its control-port section names these notices, in that order: %s"
                 % ", ".join(readme_doc.control_port_note_ids(languages[0], languages=languages)))
    for language in languages:
        try:
            readme = readme_doc.readme_text(language)
        except ValueError as exc:
            return 2, lines + ["[FAIL] %s" % exc], None
        readme_name = common.readme_name(language, languages)
        with io.open(os.path.join(stage, readme_name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(readme)
        lines.append("[INFO] licenses/Qt-SOURCE-OFFER.txt and %s are generated by the script"
                     "(language %s; every sentence comes from %s/%s, the menu names in it from the %s column of"
                     " %s, and it names the language when reading it and does not follow the build machine region)"
                     % (readme_name, language, readme_doc.PROSE_DIR_REL,
                        readme_doc.prose_name(language, languages), language, common.I18N_CATALOG_REL))
    rc, more, text_records = place_text_files(stage, stage_root or os.path.dirname(stage),
                                           exes[common.GUI_PACKAGE_NAME], lines,
                                           library_dirs=run_library_dirs(qt_root),
                                           stub_exe=exes[common.CLI_PACKAGE_NAME])
    lines += more
    if rc != 0:
        return rc, lines, None

    components = {}
    for name in exes:
        components[name] = "app"
    for rel in at_root:
        components[rel] = "cpython"
    for record in qt_records:
        components[record["path"]] = "qt"
    for record in crt_records:
        components[record["path"]] = "crt"
    for record in pyside6_records:
        components[record["path"]] = "pyside6"
    for record in license_records:
        components[record["path"]] = "licenses"
    components[common.README_NAME] = "app"
    for record in text_records:
        components[record["path"]] = record["component"]
    extra_files = [rel for rel in common.walk_files(stage)
                   if rel not in components and rel != common.MANIFEST_NAME]
    for rel in sorted(extra_files):
        components[rel] = "cpython" if rel.startswith(common.PYTHON_DIR + "/") else "licenses"
    files = []
    for rel in sorted(components):
        full = os.path.join(stage, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            return 2, lines + ["[FAIL] after the assemble %s is not in the staging directory" % rel], None
        files.append({"path": rel, "size": os.path.getsize(full),
                      "sha256": common.sha256_file(full), "component": components[rel]})
    commit, commit_time = git_info()
    manifest = {
        "package": {"name": package_name(version), "version": version, "platform": common.MANIFEST_PLATFORM,
                    "build_type": "Release", "archive_root": package_name(version) + "/"},
        "tool": {"version": version, "version_line": "MikuMikuDream %s (tool version)" % version,
                 "version_source": "顶层 CMakeLists.txt 的 project(MikuMikuDream VERSION ...)"},
        "python": {"version": python_embed.SHIPPED_VERSION, "abi": python_embed.abi(),
                   "pin_source": "tools/runtime/verify_python_pin.py",
                   "source": python_runtime_source(qt_root),
                   "exe_root": at_root, "python_dir": common.PYTHON_DIR,
                   "layout_note": ("python3XX.dll/python3.dll 必须在 exe 旁（导入项）；标准库与 ._pth 在 python/ 里"
                                   if common.IS_WINDOWS else
                                   "python/ 就是那个 CPython 前缀（lib/libpythonX.Y.so.1.0 与 lib/pythonX.Y/）："
                                   "产品在运行期把 <exe 目录>/python 当 home")},
        "qt": {"version": verify_qt.QT_VERSION, "pin_source": "tools/runtime/verify_qt.py",
               "archives": list(verify_qt.QT_ARCHIVES),
               "modules": list(verify_qt.QT_MODULES),
               "whitelist": list(deploy_qt.whitelist_paths(qt_root)),
               "dropped": dict(common.QT_DROPPED),
               "files": [{key: record[key] for key in ("path", "sha256", "size")}
                         for record in qt_records]},
        "pyside6": {"version": verify_pyside6.PIN, "pin_source": "tools/runtime/verify_qt.py QT_VERSION (the criterion is "
                                                     "in tools/runtime/verify_pyside6.py)",
                    "abi": verify_pyside6.ABI,
                    "site_packages": deploy_pyside6.SITE_IN_PACKAGE,
                    "pth_line": python_embed.SITE_PACKAGES_REL,
                    "wheel_source": "tools/runtime/pyside6_wheels.py (files in the wheel directory, installed into "
                                    "$%s)" % verify_pyside6.PREFIX_ENV,
                    "wheels": [dict(record) for record in pyside6_wheels.records()[0]],
                    "files": [{key: record[key] for key in ("path", "sha256", "size")}
                              for record in pyside6_records],
                    "kept": list(deploy_pyside6.PYSIDE6_KEPT),
                    "dropped": deploy_pyside6.dropped_table(),
                    "ignored": dict(deploy_pyside6.PYSIDE6_IGNORED),
                    "trim_note": ("the wheel's own Qt build is dropped where the pinned Qt covers the modules used; "
                                  "whether that works is not argued, it is run: check_portable runs the packaged GUI "
                                  "and reads qVersion and QLibraryInfo out of it")},
        "crt": {"files": crt_records,
                "redist_doc": common.REDIST_DOC_URL if common.IS_WINDOWS else None,
                "rule": ("重新分发的运行库必须不旧于工具集（主版本相同、次版本不低于）；全包 vcruntime*.dll "
                         "每个名字恰好一份" if common.IS_WINDOWS else
                         "这个平台上的 C/C++ 运行库属于发行版（glibc / libstdc++）：包里**没有**第二份，"
                         "包要求的发行版底线写在 docs/build/portable.md"),
                "toolset_version": deploy_crt.toolset_version(build_dir=exe_dir)},
        "licenses": license_records + [{"path": "licenses/Qt-SOURCE-OFFER.txt"},
                                       {"path": common.README_NAME}],
        "text_files": [dict(record, why=record.get("why") or common.text_file_entry(record["path"])["why"])
                       for record in text_records],
        "files": files,
        "reproducible": {"archive": common.ARCHIVE_SUFFIX.lstrip("."),
                         "mtime": ("1980-01-01T00:00:00" if common.IS_WINDOWS else "0 (the epoch)"),
                         "compression": "deflate level 9",
                         "file_order": "sorted by path",
                         "metadata": ("create_system=0, no extra fields" if common.IS_WINDOWS
                                      else "uid/gid 0, empty owner names, mode from the executable bit only"),
                         "note": "生成时间不在这里（它进不了包，否则归档就不是逐字节可复现的）"},
        "source": {"commit": commit, "commit_time": commit_time},
    }
    common.write_json(os.path.join(stage, common.MANIFEST_NAME), manifest)
    lines.append("[OK] the manifest is written: %s (%d files)" % (common.MANIFEST_NAME, len(files)))
    return 0, lines, manifest


def python_runtime_source(qt_root):
    if common.IS_WINDOWS:
        return {"kind": "embeddable-archive", "name": python_embed.ARCHIVE_NAME,
                "sha256": python_embed.PUBLISHED_SHA256, "size": python_embed.PUBLISHED_SIZE,
                "url": python_embed.URL, "published_at": python_embed.RELEASE_PAGE}
    return {"kind": "pinned-prefix",
            "prefix": "the pinned CPython prefix the build links against ($MMDM_PYTHON_ROOT; "
                      "tools/runtime/verify_python_pin.py pins the series)",
            "libpython": python_embed.shared_library_name(),
            "stdlib": "lib/python%s" % python_embed.SERIES}


def git_info(root=common.REPO_ROOT):
    """返回 (commit, committer date)；拿不到就是 (None, None)。"""
    def run(args):
        try:
            proc = subprocess.run(["git"] + args, cwd=root, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.SubprocessError):
            return None
        return (proc.stdout or "").strip() if proc.returncode == 0 else None
    commit = run(["rev-parse", "HEAD"])
    stamp = run(["log", "-1", "--format=%cI"])
    return commit, stamp


def run(stage_root, name, dist, stage_only=False, closure=True):
    """先判全部判据再打归档；返回 (rc, [行])，判据不过就不出包。"""
    stage = os.path.join(stage_root, name)
    rc, lines, manifest = check_portable.check_tree(stage, closure=closure)
    if rc != 0:
        return rc, lines + ["[FAIL] a criterion did not hold => **no archive is produced** (a broken package is worse than no package)"]
    archive_name = name + common.ARCHIVE_SUFFIX
    archive_path = os.path.join(dist, archive_name)
    # 归档只收清单声明的文件：判据可能留下 __pycache__ 等运行期文件。
    declared = [entry["path"] for entry in manifest["files"]]
    names = [name + "/" + rel for rel in sorted(declared + [common.MANIFEST_NAME])]
    digest = common.write_archive(stage_root, archive_path, names)
    lines.append("[OK] the archive is built: %s" % archive_path)
    lines.append("[INFO]   %d entries, %d bytes, sha256=%s"
                 % (len(names), os.path.getsize(archive_path), digest))
    if stage_only:
        return 0, lines
    build_info = {
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "archive": {"name": archive_name, "size": os.path.getsize(archive_path), "sha256": digest},
        "stage": stage,
        "note": "生成时间住在这里（不进包）：manifest.json 里的任何字段都会改变归档的字节，"
                "所以「不参与可复现性」的字段只能放在包外。",
    }
    info_path = os.path.join(dist, name + ".build-info.json")
    common.write_json(info_path, build_info)
    lines.append("[OK] the build info (not shipped in the package): %s" % info_path)
    return 0, lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="produce the portable archive with one command (tickets 06/07/08)")
    parser.add_argument("--exe-dir", default=None, help="the product directory of the portable build (default build/portable-build)")
    parser.add_argument("--qt-root", default=None, help="the Qt install root (default $MMDM_QT_ROOT, then the automatic candidates)")
    parser.add_argument("--stage-root", default=None, help="the staging root (default build/dist/stage)")
    parser.add_argument("--dist", default=None, help="the product directory (default build/dist)")
    parser.add_argument("--stage-only", action="store_true", help="only assemble and judge, do not build the archive")
    parser.add_argument("--from-stage", action="store_true", help="only judge and build the archive (do not reassemble)")
    parser.add_argument("--no-closure", action="store_true", help="skip the import table closure")
    parser.add_argument("--print-info", action="store_true", help="print the inputs and the criteria that will be used")
    args = parser.parse_args(argv)

    exe_dir = exe_dir_path(args.exe_dir)
    dist = os.path.abspath(args.dist) if args.dist else os.path.join(common.REPO_ROOT,
                                                                     DEFAULT_DIST.replace("/", os.sep))
    stage_root = (os.path.abspath(args.stage_root) if args.stage_root
                  else os.path.join(dist, "stage"))
    version = common.project_version() or "0.0.0"
    name = package_name(version)
    if args.print_info:
        print("[INFO] package name: %s (the archive is %s%s)" % (name, name, common.ARCHIVE_SUFFIX))
        print("[INFO] version: %s (top-level CMakeLists.txt)" % version)
        print("[INFO] exe directory: %s" % exe_dir)
        print("[INFO] staging root: %s" % stage_root)
        print("[INFO] product directory: %s" % dist)
        print("[INFO] Qt pin: %s (tools/runtime/verify_qt.py)" % verify_qt.QT_VERSION)
        print("[INFO] CPython: shipped %s (a fact), pinned series %s (tools/runtime/verify_python_pin.py), "
              "runtime source %s" % (python_embed.SHIPPED_VERSION, python_embed.SERIES, python_embed.RUNTIME_SOURCE))
        print("[INFO] bindings: PySide6-Essentials and shiboken6 %s / %s (the Qt pin; tools/runtime/verify_pyside6.py), "
              "shipped as %s" % (verify_pyside6.PIN, verify_pyside6.ABI, deploy_pyside6.SITE_IN_PACKAGE))
        print("[INFO] fetch back with: mise run pack")
        return 0
    try:
        if args.from_stage:
            rc, lines = run(stage_root, name, dist, stage_only=False, closure=not args.no_closure)
        else:
            stage = os.path.join(stage_root, name)
            shutil.rmtree(stage, ignore_errors=True)
            os.makedirs(stage, exist_ok=True)
            rc, lines, _manifest = assemble(stage, exe_dir, args.qt_root, stage_root=stage_root)
            if rc == 0:
                more_rc, more = run(stage_root, name, dist, stage_only=args.stage_only,
                                    closure=not args.no_closure)
                rc = more_rc
                lines += more
    except PackUnavailable as exc:
        print(str(exc))
        return 4
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    sys.exit(main())
