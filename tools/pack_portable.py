#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一条命令产出便携 zip（票 06，含 07/08 的落地）。

## 做什么（顺序就是依赖顺序）

  1. 两个 exe 从**便携构建**目录拿（`build/portable-build/`，由 `mise run portable-build` 先建）——
     那一次构建不烘 `MMDM_PYTHON_HOME`（发布包里一个构建机绝对路径都不许有，用户故事 13）；
  2. 官方 embeddable CPython：先校验 sha256（票 02 的那一份实现），再按**唯一一份**布局规则摊开
     （`python_embed.stage_runtime`：python3XX.dll 去包根，其余进 python/）；
  3. Qt：按白名单收，并先与 `windeployqt --list relative` 双向核对（票 03）；
  4. VC++ 运行库：从可分发的 Redist 目录取，校验版本规则，然后**全包去重**（票 04）；
  5. 许可与声明（票 07）：Qt 的两份全文 + 本仓库 LICENSE + THIRD_PARTY_NOTICES + CPython 自带的
     LICENSE.txt（原样搬，不另抄） + 我们写的 Qt 源码获取途径；票 06 README 的"怎么用"那一节
     按**这个二进制自己**报的 app_actions() 生成（读不回那份清单 / 少一句人话 ⇒ 打包红），
     而 README 的其余散文与那一节的每一句说明按语言从界面文案目录 i18n/catalog.tsv 取
     （票 02：一种语言一份 README，缺那一列 ⇒ 打包红，不回落英文）；
  6. 写 `manifest.json`（每个文件的相对路径 + sha256 + 大小 + 组件），然后用
     `tools/check_portable.py` 的**全部判据**判一遍暂存目录 —— 缺一个必需文件就在这里失败，
     **不会**产出一个残缺的 zip；
  7. 打 zip（票 08：固定顺序 / 固定 mtime / 固定压缩级别 / 固定元数据），并写一份**不在包里**的
     `<name>.build-info.json`（生成时间这类不参与可复现性的字段只住在这里）。

## 用法

    <python> tools/pack_portable.py                       # 组装 + 判 + 打 zip
    <python> tools/pack_portable.py --stage-only          # 只组装（给反证用）
    <python> tools/pack_portable.py --from-stage          # 只判 + 打 zip（"暂存目录缺文件"那条反证走这里）
    <python> tools/pack_portable.py --print-info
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
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import api_doc_internal      # noqa: E402
import check_portable        # noqa: E402
import control_port_doc      # noqa: E402
import deploy_crt            # noqa: E402
import deploy_qt             # noqa: E402
import portable_common as common   # noqa: E402
import python_embed          # noqa: E402
import skill_doc             # noqa: E402
import verify_qt             # noqa: E402

DEFAULT_EXE_DIR = os.path.join("build", "portable-build")
DEFAULT_DIST = os.path.join("build", "dist")
EXE_DIR_ENV = "MMDM_PACK_EXE_DIR"


class PackUnavailable(Exception):
    """缺构建产物 / 缺 Qt / 缺运行时归档 ⇒ **响亮 skip**（原因 + 全部候选 + 取回命令）。

    按 spec 的用户故事 18：缺 Qt 或缺构建产物时打包用例要**响亮**跳过，而不是静默变绿。
    """


def package_name(version):
    return "MikuMikuDream-%s-win64-portable" % version


def exe_dir_path(explicit=None, root=common.REPO_ROOT):
    declared = explicit or os.environ.get(EXE_DIR_ENV)
    if declared:
        return os.path.abspath(declared)
    return os.path.join(root, DEFAULT_EXE_DIR.replace("/", os.sep))


def find_exes(exe_dir):
    """-> ({包内名: 绝对路径}, [缺的])"""
    found, missing = {}, []
    for build_name, package_name_ in common.EXE_MAP:
        path = os.path.join(exe_dir, build_name)
        if os.path.isfile(path):
            found[package_name_] = path
        else:
            missing.append(build_name)
    return found, missing


def check_portable_build(exe_dir, cli_path):
    """跑一次 `--python-info`：确认这是**便携构建**（没有烘进去的 home）。-> (rc, [行])。

    为什么要单独判这一条：机器路径扫描（check_portable）能抓住"包里出现了绝对路径"，但它给出的
    诊断是"某个文件里出现了某个串"；这一条给出的是**原因**（"你拿开发构建的 exe 来打包了"）。
    """
    try:
        proc = subprocess.run([cli_path, "--python-info"], capture_output=True, text=True,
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


#: README 的版式：那几句一行一行地摆（空串 = 一个空行），以及**哪几句是一节**。
#: **文案一个字都不在这里** —— 每一句都住在 i18n/catalog.tsv（与窗口的界面文本同一份来源），按语言取。
README_HEAD_KEYS = ("readme.intro", "readme.cli.lead", "readme.cli.help", "readme.cli.version",
                    "readme.cli.python_info", "readme.cli.data_dir")
README_CONTENTS_KEYS = ("readme.contents.heading", "readme.contents.entry_points", "readme.contents.qt",
                        "readme.contents.python", "readme.contents.python_scripts", "readme.contents.crt",
                        "readme.contents.licenses", "readme.contents.docs", "readme.contents.mcp",
                        "readme.contents.manifest")
#: agent 那一面那一节（票 06）：位置在清单那一节**之后**、数据那一节之前（见 readme_text）。
#: 它说两件事：包里那个客户端目录（mcp/）进 PATH，以及包里那两份文档复制到 skill 安装位置。
#: 位置那句话写的是**常见位置**（用户目录下与工作目录下的 .agents/skills/）并以 harness 的实际约定为准
#: —— 各种 harness 找 skill 的地方不一样，写死一个路径就是把一种约定当成所有约定。
#: 这一节**只点** SKILL 与 Python API 那两份文档的名字：控制端口那份文档的读者不是 SKILL 的读者
#: （它的指路那一句在控制端口那一节里，见 common.CONTROL_PORT_DOC_KEY）。
README_AGENT_KEYS = ("readme.agent.heading", "readme.agent.path", "readme.agent.skill", "readme.agent.where")
README_DATA_KEYS = ("readme.data.heading", "readme.data.writable", "readme.data.readonly",
                    "readme.data.which")


def readme_text(language, actions, control_port_ids):
    """面向用户的 README，**点名一种语言**的那一份。

    票 06 "怎么把一个模型和一段动作装上（照着做）"那一节的**显示文本**是**生成**出来的，来自
    **包里那个二进制自己**报的 app_actions()（调用方先用 check_portable.packaged_actions() 跑一次
    窗口探针把它读回来）—— 于是"文档里写的名字"与"菜单里印的名字"不可能漂成两份（手抄两份的话迟早
    对不上，而"菜单是死项"这件事正是上一轮从包验收底下走过去的那一个）。

    票 06 起它还多一节（README_AGENT_KEYS）：清单那一节之后说 agent 那一面怎么装（把包里的 mcp/ 放进
    PATH、把包里那两份文档复制到 skill 安装位置），清单里也补上 docs/ 与 mcp/ 两行。

    票 02 起，README 的**散文**（每一节的标题、每一句说明、每一条人话）从界面文案目录 i18n/catalog.tsv
    的**这一种语言**那一列取 —— 与窗口里印的菜单名同一份来源。于是 README.txt（en）与
    README.zh.txt（zh）真的是两种语言；缺一列不回落英文，打包时由 common.readme_language_problems()
    点名（回落就等于两份 README 又变成同一份）。三个会变的事实（版本 / Qt / CPython）是目录里那三个
    具名格子（%version / %qt / %cpython），填的是 common.readme_fills() 那一份。
    """
    def line(key):
        return common.catalog_text(key, language)

    title = line("readme.title")
    # 版式（各节之间的空行、标题下面那条等号线、行首）住在这里；段与段自己起行，读者用眼睛看。
    parts = [title,
             "=" * len(title),
             "",
             "\n".join(line(key) for key in README_HEAD_KEYS),
             "",
             common.walkthrough_section(actions, language),
             "",
             "\n".join(line(key) for key in README_CONTENTS_KEYS),
             "",
             "\n".join(line(key) for key in README_AGENT_KEYS),
             "",
             "\n".join(line(key) for key in README_DATA_KEYS),
             "",
             line("readme.no_install")]
    section = common.control_port_section(control_port_ids, language)
    if section:
        parts += ["", section]
    return "\n".join(parts) + "\n"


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
  我们用到的模块只有 qtbase 与 qtdeclarative 两份，只需要它们的源码；官方源码包发布页同时公布
  每一份的 sha256（下载后请自行核对：本包不复制官方发布页的哈希，避免转抄出错）。

三、我们只用了 qtbase 与 qtdeclarative（没有 GPL-only 模块）
  * 怎么核对：本包只包含下面这些 Qt 文件；tools/verify_qt.py 的 QT_ARCHIVES 是
    ["qtbase", "qtdeclarative"]，那是"装了什么"的唯一判据（顶层 CMakeLists.txt 在 configure 阶段
    把它当硬判据）；每个 QML 模块的 qmldir 与插件也在那份 pin 的文件清单里。
%s

四、本包里的 Qt 文件（全部）
%s

  QML 模块（整份目录收）：
%s

五、Qt 许可正文
  licenses/Qt-LGPL-3.0.txt、licenses/Qt-GPL-3.0.txt（与 qtbase %s 源码里那一份逐字节相同，
  licenses/README.md 记了来源 URL 与 sha256）。
""" % ("=" * 40, qt_version, qt_version, qt_version,
       "  * 未使用 SQL / 任何 GPL-only 模块；白名单之外的东西一律不收（有判据）。",
       files, modules, qt_version)


def copy_licenses(stage, archive):
    """许可（票 07）。-> (rc, [行], [记录])。CPython 的 LICENSE.txt **从归档里原样取**（不另抄）。"""
    lines, records = [], []
    python_members = python_embed.archive_members(archive)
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
        elif source.startswith("python:"):
            member = source.split(":", 1)[1]
            if member not in python_members:
                return 2, lines + ["[FAIL] the embeddable archive has no %s (keeping it is a condition of PSF-2.0)"
                                   % member], records
            if not os.path.isfile(python_license):
                return 2, lines + ["[FAIL] %s is not in the staging directory (the runtime step should already have put it there)"
                                   % python_license], records
            shutil.copyfile(python_license, target)
            lines.append("[INFO]   %s <- python/%s (copied as it is, not copied a second time)" % (rel, member))
        else:
            continue          # generated: 由调用方写
        records.append({"path": rel, "source": source, "sha256": common.sha256_file(target),
                        "size": os.path.getsize(target)})
    return 0, lines, records


# ============================ 随包文本文件（渲染出来的那一份 + 按字节搬的那些） ============================


def qt_bin(qt_root):
    """那一份 pin 的 Qt 的 bin 目录（那个窗口程序要加载的动态库都在这里）。

    为什么要给这个目录：`--api-json` 从**窗口那个程序**读（它是那两份模块块的超集，见 api_exit），
    而它链着 Qt —— 它在构建目录里跑的时候，自己的目录里没有那些动态库（包内那一份才有，那里是
    deploy_qt 摆好的位置）。判据那一侧起同一个程序时给的也是这一份（tests 的 gui_environment），
    所以两处读的是同一个前端、同一份 Qt。
    """
    return os.path.join(qt_root, "bin")


def api_exit(exe, qt_bin_dir=None, timeout=300):
    """跑一次**刚构建出来的窗口那个程序**的 --api-json（注册表的机器可读出口）。

    为什么读的是窗口那一份：它是**超集** —— 算子层那一块之外还报界面层那一块，所以"这一版有哪几层"
    这句话只有它答得全（命令行那一份里界面层那一块整个缺席，于是随包那几份文档会漏掉包里真有的那一个
    模块）。四份随包文本都从这一份渲染，判据那一侧对着的也是包里那个窗口程序。
    为什么跑的是刚构建出来的那一个而不是手跑一次或某份旧的：文档与清单的每一行都从这里来；读了别的
    构建的出口，就等于把上一个构建的声明打进这个包里。净化环境（语言钉死）+ cwd 在包外；
    那个程序要的 Qt 的 bin 目录由调用方点名（不点名就只看 PATH 上有什么 —— 净化环境里没有 Qt）。
    -> (payload 或 None, [行])
    """
    work, tried = common.work_dir_outside(common.REPO_ROOT)
    if work is None:
        return None, ["[FAIL] cannot create a working directory outside the repository (reading the exit means running that exe there): %s"
                     % "; ".join(tried)]
    env = common.purified_env()
    if qt_bin_dir:
        env["PATH"] = os.path.abspath(qt_bin_dir) + os.pathsep + env["PATH"]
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


def write_staging_attributes(stage_root, lines):
    """给**暂存根**写一份 .gitattributes（`%s`），覆盖渲染出来的那份文本。

    规则住在被管的那棵树**旁边**（不做仓库根通配 —— 那会一次动几百个文件的字节）。
    判据用 `git check-attr text eol -- <包内那份文件>` 核它读到的正是 text=set / eol=lf。
    这份文件住在**暂存根**（包树的上一层）⇒ 它不进包、不进 manifest。
    """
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
    """先把**按字节搬进来**的那些随包文本放进暂存目录 —— 必须在读菜单清单**之前**。

    为什么：菜单名是按语言从那份目录里取的（tr()），所以读它的时候目录必须已经在包里；
    否则 tr() 回落成 key，于是每一份 README 的菜单那一节都会印一串 key，而判据是拿同一个二进制
    在**同一种语言**下报的菜单清单来对账的（那时它读到的是真名字）⇒ 红，而且红得莫名其妙。
    """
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
        shutil.copyfile(source, target)
        lines.append("[INFO] %s <- %s (copied as it is, before the menu listing is read)" % (rel, entry["origin"]))
    return rc


def place_text_files(stage, stage_root, exe, lines, qt_bin_dir=None):
    """按 tools/portable_common.py 的 PACKAGE_TEXT_FILES 摆好随包的文本文件。-> (rc, [行], 记录)

    四份文档在同**一趟**里从**同一份出口**产出 ：读一次 `--api-json`（payload）、渲染一次那份
    Python API 文档（doc_text），SKILL 数的就是**这一串字节**的行号 —— 两处各读一次出口、各渲染一遍
    的话，SKILL 里的行号可能指的是另一份文档（那正是"指针"这件事要挡住的那种错）。内部算子清单与
    控制端口那两份也是这一趟的产物（只要 payload，前者还与那份文档同一个渲染函数、只换过滤器），
    所以同一个包里的四份文档说的是同一个出口。
    那一份出口是**窗口那个程序**的（exe 由调用方点名）：只有它报得出界面层那一块，于是"这一版有
    哪几层"这句话在三份文档里与包里真有的东西一致；qt_bin_dir 是它要加载的 Qt 的 bin 目录。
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
                payload, more = api_exit(exe, qt_bin_dir)
                lines += more
                if payload is None:
                    return 2, lines, records
            doc_text = common.api_doc.api_doc_text(payload)
            # 恒 LF：行尾是接口的一部分），所以写的时候就把 newline 定死。
            with io.open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(doc_text)
            lines.append("[INFO] %s <- generated:%s (%d bytes; the rendered result of that registry exit)"
                         % (rel, common.api_doc.GENERATED_API_JSON_DOC, len(doc_text.encode("utf-8"))))
        elif origin == "generated:" + api_doc_internal.GENERATED_API_JSON_INTERNAL_DOC:
            #   内部算子清单：与那份文档同一份 payload、同一个渲染函数，只把过滤器换成内部那一半。
            #   payload 已经读过就不再跑一次 --api-json，所以两份文档说的是同一个出口。
            if payload is None:
                payload, more = api_exit(exe, qt_bin_dir)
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
            # SKILL：同一趟、同一份出口、同一串文档字节。它自己不写第二份表，只写指针 —— 所以
            #   **写出去之前先判一遍指针**（skill_doc 那一份判据）：行号数歪了就打包红、不产出包，
            #   而不是打出一份"指错地方"的 SKILL 让它静默通过。
            if payload is None:
                payload, more = api_exit(exe, qt_bin_dir)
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
            #   控制端口那份文档：与上面两份**同一趟、同一份出口**（payload 已经读过就不再跑一次
            #   --api-json）。正文由渲染器把出口那一块与并排的散文源合起来（tools/control_port_doc.py），
            #   所以这里只写那一串字节。
            if payload is None:
                payload, more = api_exit(exe, qt_bin_dir)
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
            # README 的**每一种语言**都在 assemble 那一步渲染好了（它要读菜单清单才能生成那一节）；
            # 这里只把它记进清单与部署白名单（所以包内每一份语言版都在四处那张表里）。
            if not os.path.isfile(target):
                return 2, lines + ["[FAIL] %s should be in the package but is not (the assemble step did not render it)" % rel], records
            lines.append("[INFO] %s <- generated:readme (the language copy; assemble already rendered it)" % rel)
        elif origin.startswith("repo:"):
            # 搬它在读菜单清单之前就做完了（copy_shipped_text_files）：这里只核它还在。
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
    write_staging_attributes(stage_root, lines)
    return 0, lines, records


def assemble(stage, exe_dir, qt_root=None, verbose=True, stage_root=None):
    """组装暂存目录（**判据在 check_portable**，这里只负责放东西）。-> (rc, [行], manifest 或 None)"""
    lines = []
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
    rc, more = check_portable_build(exe_dir, exes[common.CLI_PACKAGE_NAME])
    lines += more
    if rc != 0:
        return rc, lines, None
    exe_version, exe_blob = common.exe_version_line(exes[common.CLI_PACKAGE_NAME])
    if exe_version != version:
        return 2, lines + ["[FAIL] %s --version says %r while the project VERSION in the top-level CMakeLists is %r: %s"
                           % (common.CLI_PACKAGE_NAME, exe_version, version,
                              exe_blob.strip().replace("\n", " | "))], None
    lines.append("[OK] the version agrees: project VERSION == %s --version == %s"
                 % (common.CLI_PACKAGE_NAME, version))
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
        return 2, lines + ["[FAIL] tools/verify_qt.py does not consider this Qt the pinned one (rc=%d): %s"
                           % (qt_pin_rc, qt_blob.strip().replace("\n", " | "))], None
    # 交叉核对只拿 **GUI** 去问：CLI 按设计不链 Qt（问了会得到"不是 Qt 程序"，那不是错）。
    rc, more = deploy_qt.crosscheck(qt_root, exes[common.GUI_PACKAGE_NAME])
    lines += more
    if rc != 0:
        return rc, lines, None
    rc, more = deploy_qt.cli_is_qt_free(exes[common.CLI_PACKAGE_NAME], qt_root)
    lines += more
    if rc != 0:
        return rc, lines, None

    # ---- 1) 两个 exe ----
    for package_name_, source in sorted(exes.items()):
        shutil.copyfile(source, os.path.join(stage, package_name_))
        lines.append("[INFO] %s <- %s" % (package_name_, source))
    # ---- 2) 运行时（唯一的布局规则） ----
    at_root, in_python = python_embed.stage_runtime(stage, archive)
    lines.append("[INFO] python3XX.dll to the package root: %s" % ", ".join(at_root))
    lines.append("[INFO] the remaining %d files go into %s/" % (len(in_python), common.PYTHON_DIR))
    # ---- 3) Qt ----
    rc, more, qt_records = deploy_qt.collect(stage, qt_root, verbose=verbose)
    lines += more
    if rc != 0:
        return rc, lines, None
    # ---- 4) CRT + 去重 ----
    rc, more, crt_records = deploy_crt.collect(stage)
    if rc == 4:
        raise PackUnavailable("[SKIP] packaging needs the app-local VC++ runtime.\n  %s" % "\n  ".join(more))
    lines += more
    if rc != 0:
        return rc, lines, None
    rc, more = deploy_crt.dedupe_vcruntime(stage, prefer_dirs=("", common.PYTHON_DIR))
    lines += more
    if rc != 0:
        return rc, lines, None
    # ---- 5) 随包文本里**按字节搬**的那些（必须先于读菜单清单） ----
    #   界面文案目录就是这一族：菜单名按语言从它那里取，所以它在不在包里，决定了 README 的菜单
    #   那一节是真名字还是一串 key。
    rc = copy_shipped_text_files(stage, lines)
    if rc != 0:
        return rc, lines, None
    # ---- 6) 许可 + README + 源码获取途径 ----
    rc, more, license_records = copy_licenses(stage, archive)
    lines += more
    if rc != 0:
        return rc, lines, None
    offer = qt_source_offer_text(verify_qt.QT_VERSION, deploy_qt.whitelist_paths(qt_root))
    offer_path = os.path.join(stage, "licenses", "Qt-SOURCE-OFFER.txt")
    with io.open(offer_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(offer)
    # 票 06 README 的那一节从**这个二进制自己**报的菜单清单生成。读不回来 ⇒ **红**、不产出包：
    #   那一节是"用户拿到包之后照着做"的那一页，名字必须与菜单里印的**逐字相同** ——
    #   手抄两份的话迟早漂，而"菜单是死项"正是上一轮从包验收底下走过去的那一个。
    # 每一种语言**各渲染一份**：语言是显式点名的（不点名就渲染 ⇒ 那份字节会跟着构建机的区域走，
    #   而包要装的是**每一种**语言，读者按自己的区域选）。语言那份名单来自包内那份语言目录。
    # 票 02：README 的**散文**（每一节的标题、每一句说明、每一条人话）按语言从**同一份界面文案目录**
    #   取。缺一列 ⇒ 打包红：回落成英文就等于两份 README 又变成同一份（那正是这一票要消灭的那件事）。
    problems = common.readme_language_problems()
    if problems:
        return 2, lines + problems, None
    # 控制端口那三条 notice 的**文字与 id 都住在目录里**（readme.control_port.note.<id>，两种语言各一句）：
    #   控制端口**不是 .exe 的调用面**（没人拿 argv 去调它），所以那几条事实不再印在 --help 里，而由包里
    #   这份 README 说给读者听。id 与端口那份契约（tests/test_92 的 NOTICE_IDS）由 tests/test_82 双向
    #   对死；包这一侧由 tests/test_37_control_port_notices_in_the_package 判（README 里那几条 == 包内目录声明的那几条 == 契约那几条）。
    control_port_ids = common.control_port_note_ids()
    if not control_port_ids:
        return 2, lines + ["[FAIL] %s declares not a single %s key: the README of the package would not say the three facts "
                           "about the control port (no authentication / loopback only / not a security boundary)"
                           % (common.I18N_CATALOG_REL, common.CONTROL_PORT_NOTE_PREFIX)], None
    lines.append("[INFO] the control-port section of the README comes out of %s (one sentence per language, the same catalog the "
                 "window reads): %s" % (common.I18N_CATALOG_REL, ", ".join(control_port_ids)))
    for language in common.package_languages():
        actions, action_lines = check_portable.packaged_actions(stage, language)
        lines += action_lines
        if not actions:
            return 2, lines + ["[FAIL] the %s language copy of the README has to be generated from the app_actions() this GUI reports itself, "
                               "but that listing cannot be read (the reason was named above)" % language], None
        problems = common.walkthrough_notes_problems([action["name"] for action in actions])
        if problems:
            return 2, lines + problems, None
        readme = readme_text(language, [(action["name"], action["label"]) for action in actions],
                             control_port_ids)
        readme_name = common.readme_name(language)
        with io.open(os.path.join(stage, readme_name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(readme)
        lines.append("[INFO] licenses/Qt-SOURCE-OFFER.txt and %s are generated by the script"
                     "(language %s; the prose of every section comes from that language's column of %s, the menu section from the %d "
                     "app_actions() entries this binary reports itself, and it names the language when reading it and does not follow "
                     "the build machine region)"
                     % (readme_name, language, common.I18N_CATALOG_REL, len(actions)))
    # ---- 7) 随包的文本文件收尾（渲染出来的那份文档 + 把每一条记进清单） ----
    #   渲染的输入是**刚构建出来的窗口那个程序**的 --api-json（不是手跑一次，也不是上一份产物）：
    #   只有它那一份报得出界面层那一块，所以"这一版有哪几层"这句话在三份文档里是**超集**那一份的答案。
    rc, more, text_records = place_text_files(stage, stage_root or os.path.dirname(stage),
                                           exes[common.GUI_PACKAGE_NAME], lines,
                                           qt_bin_dir=qt_bin(qt_root))
    lines += more
    if rc != 0:
        return rc, lines, None

    # ---- 6) 清单 ----
    components = {}
    for name in exes:
        components[name] = "app"
    for rel in at_root:
        components[rel] = "cpython"
    for record in qt_records:
        components[record["path"]] = "qt"
    for record in crt_records:
        components[record["path"]] = "crt"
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
        "schema": common.MANIFEST_SCHEMA,
        "package": {"name": package_name(version), "version": version, "platform": "windows-x64",
                    "build_type": "Release", "zip_root": package_name(version) + "/"},
        "tool": {"version": version, "version_line": "MikuMikuDream %s (tool version)" % version,
                 "version_source": "顶层 CMakeLists.txt 的 project(MikuMikuDream VERSION ...)"},
        "python": {"version": python_embed.SHIPPED_VERSION, "abi": python_embed.abi(),
                   "pin_source": "tools/verify_python_pin.py",
                   "archive": {"name": python_embed.ARCHIVE_NAME,
                               "sha256": python_embed.PUBLISHED_SHA256,
                               "size": python_embed.PUBLISHED_SIZE,
                               "url": python_embed.URL,
                               "published_at": python_embed.RELEASE_PAGE},
                   "exe_root": at_root, "python_dir": common.PYTHON_DIR,
                   "layout_note": "python3XX.dll/python3.dll 必须在 exe 旁（导入项）；"
                                  "标准库与 ._pth 在 python/ 里"},
        "qt": {"version": verify_qt.QT_VERSION, "pin_source": "tools/verify_qt.py",
               "archives": list(verify_qt.QT_ARCHIVES),
               "whitelist": list(deploy_qt.whitelist_paths(qt_root)),
               "dropped": dict(common.QT_DROPPED),
               "files": [{key: record[key] for key in ("path", "sha256", "size")}
                         for record in qt_records]},
        "crt": {"files": crt_records, "redist_doc": common.REDIST_DOC_URL,
                "rule": "重新分发的运行库必须不旧于工具集（主版本相同、次版本不低于）；"
                        "全包 vcruntime*.dll 每个名字恰好一份",
                "toolset_version": deploy_crt.toolset_version()},
        "licenses": license_records + [{"path": "licenses/Qt-SOURCE-OFFER.txt"},
                                       {"path": common.README_NAME}],
        # 随包文本文件：放法 + 理由 + 判据读的那份 sha（判据按它与包内字节对账）。
        "text_files": [dict(record, why=common.text_file_entry(record["path"])["why"])
                       for record in text_records],
        "files": files,
        "reproducible": {"zip_mtime": "1980-01-01T00:00:00", "compression": "deflate level 9",
                         "file_order": "sorted by path", "metadata": "create_system=0, no extra fields",
                         "note": "生成时间不在这里（它进不了包，否则 zip 就不是逐字节可复现的）"},
        "source": {"commit": commit, "commit_time": commit_time},
    }
    common.write_json(os.path.join(stage, common.MANIFEST_NAME), manifest)
    lines.append("[OK] the manifest is written: %s (%d files)" % (common.MANIFEST_NAME, len(files)))
    return 0, lines, manifest


def git_info(root=common.REPO_ROOT):
    """(commit, committer date) —— 拿不到就是 (None, None)（不进判据，只进清单）。"""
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


def run(stage_root, name, dist, stage_only=False, dumpbin=True):
    """判（**全部判据**）+ 打 zip。-> (rc, [行])"""
    stage = os.path.join(stage_root, name)
    rc, lines, _manifest = check_portable.check_tree(stage, dumpbin=dumpbin)
    if rc != 0:
        return rc, lines + ["[FAIL] a criterion did not hold => **no zip is produced** (a broken package is worse than no package)"]
    zip_name = name + ".zip"
    zip_path = os.path.join(dist, zip_name)
    names = [name + "/" + rel for rel in common.walk_files(stage)]
    digest = common.write_zip(stage_root, zip_path, names)
    lines.append("[OK] the zip is built: %s" % zip_path)
    lines.append("[INFO]   %d entries, %d bytes, sha256=%s"
                 % (len(names), os.path.getsize(zip_path), digest))
    if stage_only:
        return 0, lines
    build_info = {
        "schema": common.BUILD_INFO_SCHEMA,
        "generated_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "zip": {"name": zip_name, "size": os.path.getsize(zip_path), "sha256": digest},
        "stage": stage,
        "note": "生成时间住在这里（不进包）：manifest.json 里的任何字段都会改变 zip 的字节，"
                "所以「不参与可复现性」的字段只能放在包外。",
    }
    info_path = os.path.join(dist, name + ".build-info.json")
    common.write_json(info_path, build_info)
    lines.append("[OK] the build info (not shipped in the package): %s" % info_path)
    return 0, lines


def main(argv=None):
    parser = argparse.ArgumentParser(description="produce the portable zip with one command (tickets 06/07/08)")
    parser.add_argument("--exe-dir", default=None, help="the product directory of the portable build (default build/portable-build)")
    parser.add_argument("--qt-root", default=None, help="the Qt install root (default $MMDM_QT_ROOT, then the automatic candidates)")
    parser.add_argument("--stage-root", default=None, help="the staging root (default build/dist/stage)")
    parser.add_argument("--dist", default=None, help="the product directory (default build/dist)")
    parser.add_argument("--stage-only", action="store_true", help="only assemble and judge, do not build the zip")
    parser.add_argument("--from-stage", action="store_true", help="only judge and build the zip (do not reassemble)")
    parser.add_argument("--no-dumpbin", action="store_true", help="skip the import table closure")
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
        print("[INFO] package name: %s" % name)
        print("[INFO] version: %s (top-level CMakeLists.txt)" % version)
        print("[INFO] exe directory: %s" % exe_dir)
        print("[INFO] staging root: %s" % stage_root)
        print("[INFO] product directory: %s" % dist)
        print("[INFO] Qt pin: %s (tools/verify_qt.py)" % verify_qt.QT_VERSION)
        print("[INFO] CPython: shipped %s (a fact), pinned series %s (tools/verify_python_pin.py)"
              % (python_embed.SHIPPED_VERSION, python_embed.SERIES))
        print("[INFO] fetch back with: mise run pack")
        return 0
    try:
        if args.from_stage:
            rc, lines = run(stage_root, name, dist, stage_only=False, dumpbin=not args.no_dumpbin)
        else:
            stage = os.path.join(stage_root, name)
            shutil.rmtree(stage, ignore_errors=True)
            os.makedirs(stage, exist_ok=True)
            rc, lines, _manifest = assemble(stage, exe_dir, args.qt_root, stage_root=stage_root)
            if rc == 0:
                more_rc, more = run(stage_root, name, dist, stage_only=args.stage_only,
                                    dumpbin=not args.no_dumpbin)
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
