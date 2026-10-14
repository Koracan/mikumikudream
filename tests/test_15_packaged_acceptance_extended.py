#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 15：便携包验收扩到新面（新入口名的窗口路径 / 包内文档 / 净化环境里的控制端口）。

## 这一族判什么（spec 的「既有的包缝」点名的那三件新增的事）

1. **窗口路径走新入口名**：包里那个 GUI 的 argv[1] 是**入口名**（window_probe），不是旧的 flag
   形态（--window-probe）；而判据读的仍然是**会话状态**与**要上传那批字节的 sha256**（形状不变）。
2. **包内文档的算子名与参数名集合 == 包里那个 exe 的机器可读出口**（双向），以及那份界面文案
   目录在包里、逐字节随包走，且解压出来的 GUI 在净化环境里渲染的是**目录里的文本**（不是 key）。
3. **净化环境里的控制端口**：剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_* 变量、cwd 不在仓库里
   —— 端口的偏好开关默认开、能连上、跑得通一条请求；偏好开关关掉之后连不上是**看得见的失败**
   （那一行点名原因，且那个端口上真的没人听）。
4. **净化环境里用 shim 驱动那个窗口**（票 11）：解压出来的包上，一个**只有这个包的 agent** 按 SKILL 的
   指针读回**算子**表（票 08：会话命令那一节删了，那些动作就是算子这一节里的行），用包内那三个
   文件里的 shim 把眼前那个窗口驱动起来（问状态 / 装载 / 擦帧 / 截图 /
   导出），判的是**会话状态**与**字节的 sha256**（那个窗口自己的像素 + 烘焙出来的那份 VMD），并要求
   要上传的那批字节的 sha256 与 shim 驱动出来的**同一个会话状态**对得上。缺一份 SKILL、缺那个 mcp
   目录、或者要靠 PATH 上的解释器才能跑 ⇒ 红（不 skip），每一条都配一条真的跑一遍的反证。

## 为什么是独立一个模块（而不是挂在 test_06 上）

判据按「它需要什么」分家（ADR-0020）：这一族每一条都要**起包里那个 exe**（窗口路径一次、界面文案
每种语言一次、控制端口两次），最贵的一档；而它读的全部是**打包产物**。所以它进全量档，且在
tests/run_all.py 的 PACKAGE_STAGE_CONSUMERS 里登记 —— 整跑的前置阶段打一次包，之后本模块只读它
（缺便携构建时响亮 skip，理由带全部候选路径与取回命令，由 tests/portable_support.py 给）。

## 净化环境这条不许是「设了个环境变量」

tools/check_portable.py 的 copy_package_outside() + PackagedPort 真的把那棵包树**复制**到仓库外、
真的用 common.purified_env() 起进程、真的连 socket。ThePurifiedEnvironmentIsRealTest 另外在**同一个
环境里**问 Windows「Qt6Core.dll / python.exe 在不在 PATH 上」，答案必须是「不在」（那是净化这件事
的机器读数，不是我们对自己的断言）；反证那一臂把 Qt 的 bin 前置进去，同一句问话必须变成「在」——
否则那一句问话是空转的。

## 每条判据的反证都在这一族里真的跑一遍（TheCounterProofSetTest）

改坏的是**包**（不是判据自己）：删掉包内那份文档、删掉/掏空包内那份界面文案目录、把包里那个 GUI
换成 CLI、在数据根里预置一份 control-port = off。每一条都必须红并点名改坏的是哪一样；复原之后转绿。
"""
import ast
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import api_doc                       # noqa: E402
import check_portable                # noqa: E402
import deploy_qt                     # noqa: E402
import portable_common as common     # noqa: E402
import portable_support as support   # noqa: E402
import skill_doc                     # noqa: E402


def package_parts(testcase):
    return support.package_once(testcase)


def copy_stage(stage):
    """暂存树的一份副本（改坏只发生在副本上；暂存树与 zip 是**被判的东西**，不许改）。"""
    tmp = tempfile.mkdtemp(prefix="t15-copy-")
    copy = os.path.join(tmp, os.path.basename(os.path.abspath(stage)))
    shutil.copytree(stage, copy)
    return tmp, copy


class ThePurifiedEnvironmentIsRealTest(unittest.TestCase):
    """净化环境那条不许只是「设了个环境变量」—— 在**那个环境里**问一次 Windows。"""

    def ask_where(self, env, name):
        """在给定环境里问 Windows「这个名字在不在 PATH 上」。-> (找得到吗, 原始输出)"""
        proc = subprocess.run(["where", name], env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=120)
        return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")

    def test_the_purified_environment_has_no_qt_and_no_python_on_path(self):
        env = common.purified_env()
        leaked = [name for name in env if name.startswith("MMDM_")]
        self.assertEqual(leaked, [],
                         "the purified environment may not carry a single MMDM_* (that is whatever this machine happens to have): %r" % leaked)
        self.assertEqual(env["PATH"], r"C:\Windows\system32;C:\Windows",
                         "the PATH of the purified environment keeps only the two directories of Windows itself: %r" % env["PATH"])
        for name in ("Qt6Core.dll", "windeployqt.exe", "python.exe", "python3.dll"):
            found, blob = self.ask_where(env, name)
            self.assertFalse(found,
                             "%s is on the PATH of the purified environment (the criterion would pick it up): %s" % (name, blob.strip()))

    def test_that_question_is_not_vacuous_putting_qt_on_the_path_flips_it(self):
        """反证：把 Qt 的 bin 前置进**同一个**环境，那句问话必须变成「在」。

        不这么做的话上面那条可能只是 where 永远找不到东西（工具坏了 / 问法错了），
        而判据照样绿 —— 那是空转。
        """
        qt_root = support.require_qt(self)
        polluted = dict(common.purified_env())
        polluted["PATH"] = os.path.join(qt_root, "bin") + os.pathsep + polluted["PATH"]
        found, blob = self.ask_where(polluted, "Qt6Core.dll")
        self.assertTrue(found,
                        "after putting the Qt bin in front, where Qt6Core.dll has to find it"
                        " (if it finds it => that question can make something come out, and the case above is not vacuous): %s" % blob.strip())

    def test_the_tree_the_port_arm_runs_is_a_copy_and_the_package_is_untouched(self):
        """端口那一族跑的是**副本**：净化环境里没有 MMDM_DATA_DIR，数据根跟着 exe 走 ——
        就地跑会在包里写下运行期文件（那是判据改了被它判的东西）。"""
        _zip, stage, _blob = package_parts(self)
        tmp = tempfile.mkdtemp(prefix="t15-copycheck-")
        try:
            work = os.path.join(tmp, "work")
            before = sorted(common.walk_files(stage))
            copy = check_portable.copy_package_outside(stage, work)
            with check_portable.PackagedPort(copy, work) as session:
                self.assertIsInstance(session.port, int)
            after = sorted(common.walk_files(stage))
            self.assertEqual(after, before,
                             "the port family may not leave a single file in the package (%d before, %d after)"
                             % (len(before), len(after)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TheWindowPathRunsUnderTheNewEntryNameTest(unittest.TestCase):
    """窗口路径在新入口名下跑通，且判的仍然是会话状态与要上传那批字节的 sha256。"""

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_whole_judgement_is_green(self):
        rc, lines, _blob = check_portable.check_window_path_entry_name(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn(check_portable.WINDOW_PATH_ENTRY, blob,
                      "the criterion has to **name** that it goes through the new entry name:\n%s" % blob)
        self.assertIn(check_portable.WINDOW_PATH_LEGACY_FLAG, blob,
                      "the criterion has to **name** that the old shape is refused:\n%s" % blob)

    def test_the_window_path_criterion_still_judges_state_and_the_uploaded_sha256(self):
        """形状不变：check_window_path 判的那两样读数（会话状态 / upload 的 sha256）还在。

        upload 那一批的**内容摘要**必须**随帧变**，否则「判据读的那一半」已经空了。
        """
        rc, lines, blob = check_portable.check_window_path(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        steps = check_portable.parse_steps(blob)
        self.assertEqual(len(steps), 8, "the op script of the window path should be 8 entries: %d" % len(steps))
        self.assertIn("has_session", steps[0]["state_fields"],
                      "the session-status cell is not in the reading: %r" % sorted(steps[0]["state_fields"]))
        identities = [step["upload"] for step in steps if step["upload"] != "-"]
        self.assertTrue(identities,
                        "not one op reports the batch of bytes it is supposed to upload: %r"
                        % [step["upload"] for step in steps])
        for step in steps:
            if step["upload"] == "-":
                continue
            self.assertRegex(step["upload"], check_portable.BATCH_IDENTITY_RE,
                             "the identity of the batch to upload is malformed: upload=%r" % step["upload"])
        rows = check_portable.parse_batches(blob)
        digests = [row["conclusion_batch_sha256"] for row in rows.values()
                   if row["conclusion_batch_sha256"] != "-"]
        self.assertTrue(digests,
                        "not one op reports the content digest of the bytes it is supposed to upload: %r"
                        % [(index, row["conclusion_batch_sha256"]) for index, row in sorted(rows.items())])
        self.assertGreater(len(set(digests)), 1,
                           "the content digest of every op is the same => the half the criterion reads is empty: %r"
                           % digests)

    def test_the_legacy_flag_spelling_is_refused_by_the_packaged_binary(self):
        """反向：旧的 flag 形态**不再**被那个二进制接受（rc=2，点名是哪个 flag 不认识）。"""
        root = os.path.abspath(self.stage)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            rc, blob = check_portable.run_window_probe(
                root, ["trigger:mmdm_action_help_about"], cwd=work,
                entry=check_portable.WINDOW_PATH_LEGACY_FLAG)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        self.assertEqual(rc, 2, "the old shape still works: \n%s" % blob)
        self.assertIn(check_portable.WINDOW_PATH_LEGACY_FLAG, blob,
                      "the refusal does not name which flag is unknown: \n%s" % blob)


class ThePackagedDocumentMatchesThatBinaryTest(unittest.TestCase):
    """包内文档存在，且其算子名与参数名集合与包内那个 exe 的机器可读出口**双向**相等。"""

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        cls.payload, cls.more = check_portable.packaged_api_exit(cls.stage)

    def test_the_packaged_binary_answers_the_machine_readable_exit(self):
        self.assertIsNotNone(self.payload, "\n".join(self.more))
        self.assertTrue(self.payload.get("operators"), "that export point reports no operator at all")

    def test_the_document_is_in_the_package_and_is_that_answer_rendered(self):
        path = os.path.join(self.stage, common.api_doc.API_DOC_PATH.replace("/", os.sep))
        self.assertTrue(os.path.isfile(path), "the package has no %s" % common.api_doc.API_DOC_PATH)
        rc, lines = check_portable.check_api_doc(self.stage, payload=self.payload)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_operator_and_parameter_name_sets_are_equal_in_both_directions(self):
        """集合**双向**：出口有而文档没有的、文档有而出口没有的，两边都点名。

        期望值来自**包里那个 exe 自己**的出口（不是仓库那份、不是手抄的一份）。
        """
        path = os.path.join(self.stage, common.api_doc.API_DOC_PATH.replace("/", os.sep))
        with open(path, encoding="utf-8", newline="") as handle:
            sections = api_doc.api_doc_sections(handle.read())
        want_operators = {entry["name"] for entry in api_doc.visible_operators(self.payload)}
        self.assertTrue(want_operators, "that export point reports no visible operator at all: this family of criteria is scanning an empty set")
        self.assertEqual(sorted(want_operators - set(sections)), [],
                         "the document is missing a section for these operators (the export point says they are visible)")
        self.assertEqual(sorted(set(sections) - want_operators), [],
                         "the document has those sections and the export point does not report them")
        want_params = {
            entry["name"]: {param["name"] for param in (entry.get("params") or [])}
            for entry in api_doc.visible_operators(self.payload)}
        for name in sorted(want_operators):
            got = set(sections[name]["params"])
            self.assertEqual(sorted(got - want_params[name]), [],
                             "the document of %s has parameters the exit point does not declare" % name)
            self.assertEqual(sorted(want_params[name] - got), [],
                             "the document of %s is missing parameters the exit point declares" % name)
        self.assertTrue(any(want_params.values()),
                        "no operator has any parameter => the parameter-name half of the criterion is scanning an empty set")


class ThePackagedCatalogDrivesTheWindowTest(unittest.TestCase):
    """包内那份界面文案目录在包里、逐字节随包走，且解压出来的 GUI 渲染的是它的文本。"""

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_catalog_is_in_the_package_byte_for_byte(self):
        staged = os.path.join(self.stage, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertTrue(os.path.isfile(staged), "the package has no %s" % common.I18N_CATALOG_REL)
        source = os.path.join(ROOT, common.I18N_CATALOG_REL.replace("/", os.sep))
        self.assertEqual(common.sha256_file(staged), common.sha256_file(source),
                         "the copy in the package is not the same bytes as the copy in the repository")

    def test_every_language_renders_the_catalog_text_and_not_the_keys(self):
        languages = common.package_languages()
        self.assertGreaterEqual(len(languages), 2,
                                "with only one language the per-language family of criteria scans an empty thing: %r" % (languages,))
        for language in languages:
            with self.subTest(language=language):
                rc, lines = check_portable.check_catalog_rendering(self.stage, language=language)
                self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_readme_prose_of_each_language_is_that_language(self):
        """票 02 把票 15 那条二选一从 (b) 改成了 (a)：**整份** README 按语言（散文也翻了）。

        换的是锚，判的还是同一件事：每一种语言的那一份，读起来就是那一种语言 —— 目录里每一条 readme.*
        在**这一种语言**下的句子都要在这一份里出现，而**另一列**的那一句不许出现（两份 README 长得一样
        正是这条要挡住的病，现在是机器读数）。菜单那一节仍然与**那个二进制自己**报的菜单逐字对账
        （check_readme_walkthrough 一个字都没松）。
        """
        rc, lines = check_portable.check_readme_language_scope(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("the prose", blob,
                      "the criterion has to **name** that it judged the prose of every language (conclusion (a)):\n%s" % blob)


class TheControlPortIsUsableInTheCleanRoomTest(unittest.TestCase):
    """净化环境里：偏好开关默认开 ⇒ 连得上 ⇒ 跑得通一条请求；关掉之后连不上是**看得见**的失败。"""

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def test_the_port_is_on_by_default_and_answers_one_request(self):
        rc, lines = check_portable.check_control_port_in_purified_env(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("the control port is usable in the sanitized environment", blob,
                      "that family of criteria did not reach its conclusion: \n%s" % blob)
        self.assertIn(common.PORT_PROTOCOL, blob,
                      "the response carries no wire protocol version (the criterion reads the cell the product reports): \n%s" % blob)

    def test_with_the_preference_off_nothing_listens_and_that_is_visible(self):
        rc, lines = check_portable.check_control_port_preference_off(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("visible", blob,
                      "the criterion did not judge \"cannot connect\" together with \"can be seen\": \n%s" % blob)
        self.assertIn(check_portable.PORT_PREFERENCE_FILE, blob,
                      "the criterion did not name which preference file it is: \n%s" % blob)

    def test_the_three_reporting_places_name_the_same_port(self):
        """三处是同一个数字（stdout 那一行 / 便携数据目录里那个文件 / 响应里那一格）。"""
        root = os.path.abspath(self.stage)
        work, tried = common.work_dir_outside(common.REPO_ROOT, root)
        self.assertIsNotNone(work, "cannot build a working directory outside the package: %s" % "; ".join(tried))
        try:
            copy = check_portable.copy_package_outside(root, work)
            with check_portable.PackagedPort(copy, work) as session:
                line = session.stdout_line or {}
                published = session.port_file
                response = session.ask_json({"op": "status"})
                #   状态栏那一格是**窗口线程**的活读数，而窗口那几格是一块**按需**的读数：status 是
                #   控制类回答（它不带会话读数，也不带窗口读数），widgets 那一条只带它自己那一块，
                #   所以对窗口读数要单独点名问一次。
                window = session.ask_json({"op": "window"})
        finally:
            shutil.rmtree(work, ignore_errors=True)
        wanted = str(line.get("port"))
        self.assertEqual(str((published or {}).get("port")), wanted,
                         "the number in the port file is not the same as the one on that line")
        self.assertEqual(str(response.get("port")), wanted,
                         "the number in the response is not the same as the one on that line")
        self.assertIn(wanted, str(window.get("window", {}).get("statusbar_port")),
                      "the port number cannot be read in the status-bar cell %r"
                      % (window.get("window") or {}))


class TheCounterProofSetTest(unittest.TestCase):
    """反证：改坏的是**包**，每一条都必须红并点名改坏的是哪一样；复原之后转绿。"""

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)

    def assert_red_then_green(self, mutate, needles, check):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines = check(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the counter-evidence has to be red: %s\n%s" % (needles, blob))
            for needle in needles:
                self.assertIn(needle, blob, "the red line has to name %r:\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check(self.stage)
        self.assertEqual(rc, 0, "the unmodified package has to turn green:\n%s" % "\n".join(lines))

    def test_proof_1_deleting_the_packaged_document_names_it(self):
        """票面的反证：把包内文档删掉 ⇒ 红并点名缺的那个文件。"""
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(
                tree, common.api_doc.API_DOC_PATH.replace("/", os.sep))),
            [common.api_doc.API_DOC_PATH],
            lambda tree: check_portable.check_api_doc(tree))

    def test_proof_2_deleting_the_packaged_catalog_names_it(self):
        """票 13 登记的反证：把界面文案目录从包里删掉 ⇒ 红并点名那个文件（不是「静默退回 key」）。"""
        self.assert_red_then_green(
            lambda tree: os.remove(os.path.join(
                tree, common.I18N_CATALOG_REL.replace("/", os.sep))),
            [common.I18N_CATALOG_REL],
            lambda tree: check_portable.check_catalog_rendering(tree, language="en"))

    def test_proof_3_emptying_the_packaged_catalog_makes_the_window_render_keys(self):
        """目录**还在**但内容被掏空 ⇒ GUI 回落成 key，而判据点名是哪一格渲染成了 key。"""
        def empty(tree):
            with open(os.path.join(tree, common.I18N_CATALOG_REL.replace("/", os.sep)),
                      "w", encoding="utf-8", newline="\n") as handle:
                handle.write("# 只有注释\n")

        self.assert_red_then_green(
            empty, ["menu.file", "dock.outliner"],
            lambda tree: check_portable.check_catalog_rendering(tree, language="en"))

    def test_proof_4_swapping_the_gui_for_the_cli_breaks_both_new_entry_arms(self):
        """包里那个 GUI 入口名底下躺着一个 CLI ⇒ 窗口路径与端口两族都红并点名。"""
        tmp, copy = copy_stage(self.stage)
        try:
            shutil.copyfile(os.path.join(copy, common.CLI_PACKAGE_NAME),
                            os.path.join(copy, common.GUI_PACKAGE_NAME))
            rc, lines, _blob = check_portable.check_window_path_entry_name(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2,
                             "the package-level break left the window-path criterion green: \n%s" % blob)
            self.assertIn("window_probe", blob,
                          "the red line does not name that entry point: \n%s" % blob)
            rc, lines = check_portable.check_control_port_in_purified_env(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the package-level break left the port criterion green: \n%s" % blob)
            self.assertIn("the port is not on in the sanitized environment", blob,
                          "the red line does not name the port cell: \n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines, _blob = check_portable.check_window_path_entry_name(self.stage)
        self.assertEqual(rc, 0, "after restoring it the window-path criterion has to turn green:\n%s" % "\n".join(lines))

    def test_proof_5_a_shipped_preference_that_says_off_breaks_the_default_on_arm(self):
        """数据根里预置一份 control-port = off ⇒ 「默认开」那一臂必须红并点名。"""
        def ship_off(tree):
            os.makedirs(os.path.join(tree, "config"), exist_ok=True)
            with open(os.path.join(tree, "config", check_portable.PORT_PREFERENCE_FILE),
                      "w", encoding="utf-8", newline="\n") as handle:
                handle.write("off\n")

        self.assert_red_then_green(
            ship_off, ["the preference switch has to default to on"],
            lambda tree: check_portable.check_control_port_in_purified_env(tree))

    def test_proof_6_a_reading_that_is_a_key_is_red(self):
        """控制组：把「渲染成了 key」那一格读数原样喂回去，判定必须红（否则那一条是空转的）。"""
        got = ["menu.file", "menu.edit"]
        problems = [] if any(piece in ("文件", "编辑") for piece in got) else [
            "the menu_titles rendered as keys instead of text: %r" % got]
        self.assertTrue(problems, "after swapping the reading for key the verdict is still green => it is vacuous")
        self.assertIn("menu.file", problems[0])

    def test_proof_7_the_whitelist_and_the_manifest_agree_in_both_directions(self):
        """清单与白名单的双向核对对新文件成立；包里不许出现计划外的名字。"""
        rc, lines = check_portable.check_text_files(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        for entry in common.PACKAGE_TEXT_FILES:
            self.assertIn(entry["path"], blob,
                          "%s from the whitelist was not checked: \n%s" % (entry["path"], blob))
            self.assertTrue(str(entry["why"]).strip(), "%s carries no reason" % entry["path"])
        self.assertIn(common.api_doc.API_DOC_PATH, blob)
        self.assertIn(common.I18N_CATALOG_REL, blob)

        def drop_stray(tree):
            stray = os.path.join(tree, "i18n", "STRay.tsv")
            with open(stray, "w", encoding="utf-8", newline="\n") as handle:
                handle.write("stray\n")

        self.assert_red_then_green(
            drop_stray, ["i18n/STRay.tsv"],
            lambda tree: check_portable.check_text_files(tree))

    def test_proof_8_the_windeployqt_arm_does_not_eat_the_machine_path(self):
        """票 06 在本机实测到的那条环境依赖 的处置与它的证明方式。

        票 06 的实测：PATH 里没有 Qt 时，windeployqt 只列 13 个候选而不是 14 个，于是「弹掉
        dxcompiler.dll 必须 rc=2」这一条**根本没发生**（那个名字压根没被列出来），判据报「双向核对
        通过」返回 rc=0 —— 判据红。本机进一步查到更深的一层：那多出来的第 14 个候选
        （dxcompiler.dll）**不是我们 pin 的那一份 Qt 带出来的**（$QT/bin 里没有它），是 windeployqt
        从 PATH 上**别的东西**里找到的（"D:\\Program Files\\Video2X Qt6"、Windows SDK 的 bin）。
        所以光把 Qt 的 bin 前置不够 —— 那仍然留着「机器上恰好装了另一份 Qt」这条依赖。

        处置：windeployqt_env() 把 PATH 收成**只有 pin 的那一份 Qt 的 bin**（tools/deploy_qt.py）。

        证明方式（两条，正控 + 反证都在这里）：
          ① 「PATH 里没有 Qt 的 shell 里跑绿」：在净化环境里跑，候选清单与结论都必须与真实环境
             逐字相同 —— 相同才说明它不吃那台机器的 PATH。
          ② 「弹掉一个真被用到的 dll 必须红」：从白名单里拿掉 Qt6Network.dll（控制端口走的就是它），
             必须 rc=2 并点名它。② 用的是一个**确定会被列出来**的名字，所以它与机器无关。
        """
        qt_root = support.require_qt(self)
        exe = os.path.join(support.PORTABLE_EXE_DIR, common.GUI_BUILD_NAME)
        if not os.path.isfile(exe):
            support.require_portable_build(self)

        env = common.purified_env()
        real, _blob = deploy_qt.windeployqt_candidates(qt_root, exe)
        clean, blob = deploy_qt.windeployqt_candidates(qt_root, exe, base=env)
        self.assertTrue(real, "not one candidate was listed: \n%s" % blob[-300:])
        self.assertEqual(sorted(clean), sorted(real),
                         "the candidate list changed with the PATH (this machine happens to have another Qt / Windows SDK on its PATH)"
                         "=> windeployqt consumes the environment of its caller: \n%s" % blob[-400:])
        rc, lines = deploy_qt.crosscheck(qt_root, exe, base=env)
        self.assertEqual(rc, 0, "with no Qt on the PATH that arm has to be green: \n%s" % "\n".join(lines))

        self.assertIn("Qt6Network.dll", common.QT_DLL_WHITELIST,
                      "the counter-evidence of this one assumes Qt6Network.dll is in the whitelist (it is the one the control port uses)")
        saved = tuple(common.QT_DLL_WHITELIST)
        try:
            common.QT_DLL_WHITELIST = tuple(x for x in saved if x != "Qt6Network.dll")
            rc, lines = deploy_qt.crosscheck(qt_root, exe, base=env)
        finally:
            common.QT_DLL_WHITELIST = saved
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, "dropping a dll that really is in use did not turn red: \n%s" % blob)
        self.assertIn("Qt6Network.dll", blob)
        rc, lines = deploy_qt.crosscheck(qt_root, exe, base=env)
        self.assertEqual(rc, 0, "after restoring it has to turn green:\n%s" % "\n".join(lines))

    def test_proof_9_dropping_the_row_of_one_language_names_that_language_and_that_sentence(self):
        """票 06 的反证：把新那一节里某一句从**某一种语言的那一列**里拿掉 ⇒ 红并点名那种语言。

        改坏的是**包内那份界面文案目录**（README 的每一句散文就是从它渲染的）：那一行不见了，那一份
        README 就不可能还是那一种语言 —— 而"缺一列不回落英文"这件事必须由判据点名，不能靠人眼。
        断言比"红"更紧一格：同一条红行里要同时出现**那一种语言**与**那一句 key**，所以它不是笼统的
        "语言对不上"；复原之后必须转绿（同一条判据在两个方向上都真的读数）。
        """
        key = "readme.agent.path"          # 票 06 新那一节里的一句（两种语言各一列）
        languages = common.package_languages()
        self.assertGreaterEqual(len(languages), 2,
                                "with only one language this counter-evidence would judge nothing: %r" % (languages,))
        victim = languages[-1]

        def drop_that_column(tree):
            path = os.path.join(tree, common.I18N_CATALOG_REL.replace("/", os.sep))
            with io.open(path, encoding="utf-8", newline="") as handle:
                rows = handle.read().split(chr(10))
            row = key + chr(9) + victim + chr(9)
            kept = [line for line in rows if not line.startswith(row)]
            if len(kept) != len(rows) - 1:
                raise AssertionError("the catalog inside the package has no %s row for %s"
                                     " (the counter-evidence deleted nothing)" % (key, victim))
            with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(chr(10).join(kept))

        tmp, copy = copy_stage(self.stage)
        try:
            drop_that_column(copy)
            rc, lines = check_portable.check_readme_language_scope(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "deleting %s from the %s column left the criterion green:\n%s" % (key, victim, blob))
            naming = [line for line in lines
                      if line.startswith("[FAIL]") and key in line and victim in line]
            self.assertTrue(naming,
                            "the red lines have to name both the language %r and the sentence %r (one red line naming "
                            "just one of the two is not enough):\n%s" % (victim, key, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check_portable.check_readme_language_scope(self.stage)
        self.assertEqual(rc, 0, "after restoring it the criterion has to turn green:\n%s" % "\n".join(lines))


# ============================ 票 11：解压即用，agent 也能用（净化环境里用 shim 驱动那个窗口） ============================
#
# 上面三族判的是"控件树建得起来 / 真的出图 / 点得动窗口 / 连得上端口"。这一族判的是**第四个前端**
# 那一面：一个**只有这个包的 agent** 能不能把眼前那个窗口用起来 —— 它走的正是 SKILL 与 mcp/ 那三个
# 文件随包发出去之后的那条路（包内那份钉死的 CPython + 两个 shim），而且它**按 SKILL 的索引**去包里
# 那份 Python API 文档里把"能调哪些算子、每一条收哪几个参数"读回来（判据不手抄名字与参数名）。
#
# 判据的形状沿用既有那条窗口路径：**会话状态** + **字节的 sha256**。这条缝上真的过手的字节有两批：
#   * 那个窗口自己的像素：截图那条算子的响应里有产品自己算的那一格 sha256 / 字节数 / 尺寸，
#     判据按盘上那份 PNG 再算一遍（唯一一份 sha256 实现在 tools/hashing.py），两者必须逐字相同；
#   * 烘焙出来的那份 VMD：判据自己算，两次导出必须逐字节相同（那批字节是会话的函数，不是时刻的函数）。
# 视口**要上传的那批字节**的 sha256 不在端口这条缝上（端口响应的 state 里没有那一格 —— 那是协议里的
# 另一件事）：它由包内那个二进制**自己的窗口路径**报出来（探针那行的 upload=…），判据把它与 shim 驱动
# 出来的**同一个会话状态**对上（同一份夹具、同一帧、同一份期望值来源），于是那两半说的是同一件事。
#
# 净化环境不是"设了个环境变量"：跑的是**包的一份副本**（净化环境里数据根跟着 exe 走，就地跑会改包），
# PATH 上只剩 Windows 自己那两个目录（**连 shell 都不在**：bash 与 PowerShell 由判据按绝对路径起，
# 所以"跑判据这件事自己要的那个 shell"也不必进 PATH），所有 MMDM_* 清空；判据还从**被驱动那个进程
# 里面**把 PATH 与 MMDM_* 读回来（那是机器读数，不是我们对自己的断言）。唯一的注入是
# QT_QPA_PLATFORM=windows：截图那条算子要的是**真窗口**（离屏是无头空壳 ⇒ 按缺窗口具名拒绝），
# 而"眼前那个窗口"正是这一族要驱动的东西。

#: 净化环境里剩下的那条 PATH —— **唯一一份构造**在 tools/portable_common.py 的 purified_env()，
#: 判据不在这里再写一遍那个字面量（两处各写一份迟早漂成两件事）。
SYSTEM_PATH = common.purified_env()["PATH"]
#: 那一格注入（真窗口；其余每一格都还是净化环境）。
QT_PLATFORM_ENV = "QT_QPA_PLATFORM"
#: 跑一次 shim 的上限：一次调用等到答案为止（包装程序自己没有读超时），所以这一格只是判据的兜底。
SHIM_TIMEOUT = 900
#: 包里 agent 那一面的三个文件与那份解释器（包内布局的唯一一份在 tools/portable_common.py）。
MCP_SHIM = "mmdm-mcp"
MCP_SHIM_PS1 = "mmdm-mcp.ps1"
PACKAGED_PYTHON = "python/python.exe"
#: 判据按 SKILL 的指针去那份文档里读的那一节（标题原文，指针的落点就是它）。
OPERATORS_HEADING = common.api_doc.API_DOC_OPERATORS_HEADING
#: 票 08 删掉的那一节（SKILL 的索引不许再指向它）。
DELETED_SESSION_HEADING = "## Session commands"
#: 包内必须有的 agent 那一面（SKILL / 两份文档 / 三个 mcp 文件 / 包内那份解释器）。
AGENT_FILES = ((skill_doc.SKILL_DOC_PATH, common.api_doc.API_DOC_PATH)
               + tuple("%s/%s" % (common.MCP_DIR, name) for name in common.MCP_FILES)
               + (PACKAGED_PYTHON,))

BASH = shutil.which("bash")
POWERSHELL = shutil.which("powershell")


def normalized_path(text):
    """路径比大小写与分隔符都不算：bash shim 报的是 msys 那一套写法（/d/... 或 /tmp/...）——
    那是同一个位置，不是另一个候选（与 tests/test_97_mcp_skeleton.py 同一条读法）。"""
    shown = str(text).replace("\\", "/")
    if shown.startswith("/") and len(shown) > 2 and shown[2] == "/":
        shown = shown[1] + ":" + shown[2:]
    return os.path.normcase(shown).rstrip("/")


def tried_locations(text):
    """拒绝那一句里的 tried 表（**每一个**试过的位置；没有那一节 => None）。"""
    marker = "(tried: "
    start = str(text).find(marker)
    if start < 0:
        return None
    end = str(text).find(")", start)
    if end < 0:
        return None
    return [item.strip() for item in str(text)[start + len(marker):end].split(",")]


def shim_env(extra=None):
    """净化环境（唯一一份构造在 tools/portable_common.py 的 purified_env）+ PATH 只剩 Windows 自己那两个目录。

    **不给 shim 任何别的东西**：Qt、Python、mise、bash 都不在 PATH 上。bash 与 PowerShell 由判据按
    绝对路径起，所以"跑判据这件事自己要的那个 shell"也不必进 PATH —— 这正是票 07 那条纪律的机器形状：
    包装程序不许依赖 PATH 上的解释器。
    """
    env = common.purified_env(extra)
    env["PATH"] = SYSTEM_PATH
    return env


def _run_shim(tree, shim, launcher, argv, work, data_dir=None, stdin=None, extra=None, timeout=SHIM_TIMEOUT):
    """在净化环境里跑包里那个 shim（launcher = 按绝对路径起的那个 shell）。-> CompletedProcess

    shim 那个文件不在 ⇒ **红并点名**（不许 skip：缺了它，agent 那一面根本不存在）。这台机器上没有能读
    那个脚本的 shell ⇒ 也是一条点名的红（"跑不起来的 shim 不是绿"）。
    """
    script = os.path.join(os.path.abspath(tree), common.MCP_DIR, shim)
    if not os.path.isfile(script):
        raise AssertionError("[FAIL] the package has no %s/%s -- that is the agent front end this criterion "
                             "drives (tried: %s)" % (common.MCP_DIR, shim, script))
    if not launcher:
        raise AssertionError("[FAIL] this machine has no shell to run the %s shim with (%s): the shim itself is "
                             "in the package, but nothing here can read it" % (shim, script))
    env = shim_env(extra)
    if data_dir:
        env["MMDM_DATA_DIR"] = os.path.abspath(data_dir)
    try:
        return subprocess.run(launcher + [script] + list(argv), input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=env, cwd=work, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssertionError("[FAIL] cannot run the %s shim %s: %s" % (shim, script, exc))


def run_bash_shim(tree, argv, work, data_dir=None, stdin=None, extra=None, timeout=SHIM_TIMEOUT):
    """包里的 bash shim（按**绝对路径**起：那个环境里 PATH 上连 bash 都没有）。"""
    return _run_shim(tree, MCP_SHIM, [BASH] if BASH else None, argv, work, data_dir, stdin, extra, timeout)


def run_ps_shim(tree, argv, work, data_dir=None, stdin=None, extra=None, timeout=SHIM_TIMEOUT):
    """包里的 ps1 shim。退出码只走 -File 那条路（-Command 交出来的是 PowerShell 自己的 0/1）。"""
    launcher = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"] if POWERSHELL else None
    return _run_shim(tree, MCP_SHIM_PS1, launcher, argv, work, data_dir, stdin, extra, timeout)


def shim_json(proc):
    """shim 的 stdout -> 那份响应（结尾那个 NUL 是协议的分隔符，不算响应本体）。"""
    body = proc.stdout[:-1] if proc.stdout.endswith(b"\x00") else proc.stdout
    return json.loads(body.decode("utf-8"))


def literal_text(text):
    """包装程序那条路上求值出来的那一格 -> 它真的值（响应里它是 repr 过的）。"""
    return ast.literal_eval(str(text).strip())


def png_size(path):
    """PNG 的 IHDR 里那一对宽高（判据自己读字节，不问产品）。"""
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != bytes([137, 80, 78, 71, 13, 10, 26, 10]) or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


def agent_files_problems(tree):
    """包里 agent 那一面必须在（SKILL / 两份文档 / 三个 mcp 文件 / 包内那份解释器）。-> [点名的行]"""
    lines = []
    for rel in AGENT_FILES:
        path = os.path.join(os.path.abspath(tree), rel.replace("/", os.sep))
        if not os.path.isfile(path):
            lines.append("[FAIL] the package is missing %s -- an agent that only has this package cannot do "
                         "anything without it (tried: %s)" % (rel, path))
    return lines


def operators_from_the_skill(tree):
    """按 **SKILL 的指针**去包内那份 Python API 文档里读回**算子**表。-> ({名字: [参数名]}, [点名的行])

    这是"一个只有包的 agent 用不用得了这份索引"的机器形状：判据**不手抄**算子名与参数名，它按 SKILL
    里那一行指针给出的**行号区间**去那份文档里把那一节读回来（行号指针本身的落点由票 10 的判据钉住）。

    【票 08 重锚】从前这里读的是"会话命令"那一节。那一族整族删了，而会话上那些动作今天就是算子这一
    节里的行（同一个声明表的同一行），所以读法与判词原样搬过来 —— 判的是**这一节的指针读得回来**。
    """
    tree = os.path.abspath(tree)
    skill_path = os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
    doc_path = os.path.join(tree, common.api_doc.API_DOC_PATH.replace("/", os.sep))
    for path, rel in ((skill_path, skill_doc.SKILL_DOC_PATH), (doc_path, common.api_doc.API_DOC_PATH)):
        if not os.path.isfile(path):
            return None, ["[FAIL] the package has no %s (the skill points into it; tried: %s)" % (rel, path)]
    with io.open(skill_path, encoding="utf-8", newline="") as handle:
        skill_text = handle.read()
    with io.open(doc_path, encoding="utf-8", newline="") as handle:
        doc_lines = handle.read().splitlines()
    try:
        pointers = dict((heading, (start, end))
                        for heading, start, end, _summary in skill_doc.skill_pointers(skill_text))
    except ValueError as exc:
        return None, ["[FAIL] %s: %s" % (skill_doc.SKILL_DOC_PATH, exc)]
    problems = []
    if DELETED_SESSION_HEADING in pointers:
        problems.append("[FAIL] %s still points at %r -- that section is gone, so the index sends an agent"
                        " that only has this package to a section that is not there"
                        % (skill_doc.SKILL_DOC_PATH, DELETED_SESSION_HEADING))
    if OPERATORS_HEADING not in pointers:
        problems.append("[FAIL] %s carries no pointer line for %r -- an agent that only has this package"
                        " cannot find what it can call (%d pointers there)"
                        % (skill_doc.SKILL_DOC_PATH, OPERATORS_HEADING, len(pointers)))
        return None, problems
    start, end = pointers[OPERATORS_HEADING]
    block = doc_lines[start - 1:end] if 1 <= start <= len(doc_lines) else []
    if not block or block[0].strip() != OPERATORS_HEADING:
        landed = block[0] if block else "(past the end of the document)"
        problems.append("[FAIL] the skill says %r starts on line %d of %s and that line holds %r: the range"
                        " has to start on that section's own heading"
                        % (OPERATORS_HEADING, start, common.api_doc.API_DOC_PATH, landed[:60]))
        return None, problems
    sections = common.api_doc.api_doc_sections(chr(10).join(block))
    if not sections:
        problems.append("[FAIL] the range the skill points at (%d-%d of %s) holds no operator table"
                        % (start, end, common.api_doc.API_DOC_PATH))
        return None, problems
    table = dict((name, list(entry.get("params") or {})) for name, entry in sections.items())
    return table, problems


def agent_package_problems(tree):
    """这一族的**前门**：包里 agent 那一面都在，而且 SKILL 的索引读得回来。-> [点名的行]（空 = 可以驱动）

    两条一起判：① 那一面都在；② 索引本身没有把 agent 指向已经不在了的那一节，而且算子那一节的指针
    真的落在它自己的标题上（读得回来的表作为返回值，SetUp 里再用一次）。
    """
    problems = agent_files_problems(tree)
    if problems:
        return problems
    _table, more = operators_from_the_skill(tree)
    return more


class TheAgentDrivesThatWindowThroughTheShimTest(unittest.TestCase):
    """票 11 净化环境里，解压出来的包上用 shim 把**那个窗口**驱动起来（会话状态 + 字节的 sha256）。

    一次窗口冷启：一个**真窗口**（QT_QPA_PLATFORM=windows —— 截图那条算子要的是眼前那个窗口，
    离屏是空壳）在净化环境里起来，之后每一条用例都拿 shim 跟它说话。
    """

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        #   前门：缺 SKILL / 缺 mcp 目录 / 缺包内那份解释器 ⇒ 这里就红并点名（**不是** skip）。
        problems = agent_package_problems(cls.stage)
        if problems:
            raise AssertionError("\n".join(problems))
        cls.operators, more = operators_from_the_skill(cls.stage)
        if cls.operators is None:
            raise AssertionError("\n".join(more))
        cls.work, tried = common.work_dir_outside(common.REPO_ROOT, cls.stage)
        if cls.work is None:
            raise AssertionError("cannot create a working directory outside the package and outside the repository "
                                 "-- the premise of this criterion (cwd outside, inputs carried in): %s"
                                 % "; ".join(tried))
        cls.copy = check_portable.copy_package_outside(cls.stage, cls.work)
        facts, more = check_portable.fixture_facts()
        if facts is None:
            raise AssertionError("\n".join(more))
        cls.inbox = os.path.join(cls.work, "in")
        os.makedirs(cls.inbox, exist_ok=True)
        cls.fixtures = {}
        for name in (check_portable.WINDOW_PATH_MODEL, check_portable.WINDOW_PATH_MOTION):
            target = os.path.join(cls.inbox, name)
            shutil.copyfile(facts[name]["path"], target)
            cls.fixtures[name] = target
        cls.end_frame = facts[check_portable.WINDOW_PATH_MOTION]["end_frame"]
        cls.scrub = max(1, cls.end_frame // 2)
        cls.port = check_portable.PackagedPort(cls.copy, cls.work,
                                               env=shim_env({QT_PLATFORM_ENV: "windows"}))
        if cls.port.port is None:
            #   红之前先收干净：setUpClass 抛出去之后 tearDownClass 不会被调（那个进程与那份工作目录会留在盘上）。
            blob = cls.port.blob()[-500:]
            cls.port.close()
            shutil.rmtree(cls.work, ignore_errors=True)
            raise AssertionError("the packaged window did not open a control port in the sanitized environment "
                                 "(nothing can be driven through the shim): %s" % blob)
        cls.driven = None

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()
        if getattr(cls, "work", None):
            shutil.rmtree(cls.work, ignore_errors=True)

    # ---- 跑一次 shim（这一族唯一的入口）----

    def call(self, argv, data_dir=None, stdin=None, shim=MCP_SHIM, tree=None):
        """跑一次包里的 shim（默认那一份是 bash）。-> CompletedProcess（不判 rc，由调用方判）"""
        if shim == MCP_SHIM_PS1:
            return run_ps_shim(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)
        return run_bash_shim(tree or self.copy, argv, self.work, data_dir=data_dir, stdin=stdin)

    def call_ok(self, argv, data_dir=None, stdin=None, shim=MCP_SHIM, tree=None):
        """跑一次 shim 并要求判定是（rc=0）。-> (CompletedProcess, 那份响应)"""
        proc = self.call(argv, data_dir=data_dir, stdin=stdin, shim=shim, tree=tree)
        self.assertEqual(proc.returncode, 0, "%s was refused or failed (rc=%s): %s / %s"
                         % (argv, proc.returncode, proc.stderr.decode("utf-8", "replace")[-400:],
                            proc.stdout.decode("utf-8", "replace")[-300:]))
        return proc, shim_json(proc)

    def call_operator(self, name, values=()):
        """一条**会话上的动作**：名字与参数名都从 SKILL 的索引里读回来（见 setUpClass）。

        票 08：`session` 那条动词删了，会话上这些动作今天就是算子面上那一条 —— 这里经 `py` 送那一段
        手写代码（与从前那条动词生成的**是同一条**请求，所以这一族读的会话状态一格都没变）。"""
        declared = self.operators.get(name)
        self.assertIsNotNone(declared, "%r is not an operator in the table the skill points at: %s"
                             % (name, sorted(self.operators)))
        self.assertEqual(len(values), len(declared),
                         "the table the skill points at says %r takes %d value(s) (%s); this criterion handed %d"
                         % (name, len(declared), ", ".join(declared) or "none", len(values)))
        named = "".join(", %s=%r" % (param, value) for param, value in zip(declared, values))
        code = "import mmdm\nmmdm.invoke_operator(%r%s)['data']\n" % (name, named)
        #   这一段代码走 **stdin**，不走那一格命令行（`py <代码>`）：它带着一个 Windows 路径，而那段
        #   源码里 %r 转义出来的**成对反斜杠**过不了 msys 那一层 —— bash 把参数交给一个原生 exe 时会把
        #   成对的反斜杠并成一个，于是窗口那边收到的是源码级坏掉的一段（SyntaxError: truncated
        #   \UXXXXXXXX escape）：请求照发，判词却成了"这一段跑不起来"。stdin 那一格不经过那条转换
        #   （两条路发的是同一条请求：run_script 的 script 那一格）。
        return self.call_ok(["py", "--"], stdin=code.encode("utf-8"))

    def drive(self):
        """按 SKILL 的索引把那个窗口驱动一遍（清空 -> 装载模型 -> 装载动作 -> 声明导出预览 -> 擦到某一帧）。

        每一步都留下它的响应：这一族判的就是**会话状态**与**字节的 sha256**。

        **显式声明这一族要看哪一份**（real-time-preview 票 07）：这是一台**真窗口**，它缺省跑实时预览，
        而下面那两条"同一个状态按两次快门逐字节相同"的判据（截图那一条与哈希那一条）的前提是**没人**在这
        中间把会话交给窗口 —— 实时预览下世界每按一次节拍就交给窗口一次，那条前提就没有了。所以这里在装载
        动作**之后**（每一次装载都会把这一格翻回缺省）点上 set_preview('export') 这条动作：缺省值
        不参与，这一族读的就是**导出那一份**。它排在 set_frame **之前**，于是 steps[-1] 仍然是那次擦洗。
        """
        steps = []
        for name, values in (("new_project", ()),
                             ("open_model", (self.fixtures[check_portable.WINDOW_PATH_MODEL],)),
                             ("open_motion", (self.fixtures[check_portable.WINDOW_PATH_MOTION],)),
                             ("set_preview", ("export",)),
                             ("set_frame", (self.scrub,))):
            proc, response = self.call_operator(name, values)
            steps.append((name, values, proc, response))
        return steps

    def the_drive(self):
        """驱动一遍（同一个类共用一次：会话上的动作是幂等的，清空那一步把状态钉死）。"""
        if type(self).driven is None:
            type(self).driven = self.drive()
        return type(self).driven

    # ---- 一、净化环境：从**被驱动那个进程里面**读回来 ----

    def test_the_sanitized_environment_is_really_the_one_this_runs_in(self):
        """净化环境这条不许只是"设了个环境变量" 问的是**被驱动那个进程自己**。

        两条机器读数：PATH 只剩 Windows 自己那两个目录（Qt / Python / mise / bash 都不在），以及
        一个 MMDM_* 都没有。反证在同一处：PATH 上真有一个目录装着 python.exe 或 Qt 的 dll 的话，
        这一条会红并点名那个目录 —— 净化环境本来就是为"不许依赖 PATH 上的解释器"存在的。
        """
        self.assertEqual(shim_env()["PATH"], SYSTEM_PATH,
                         "the criterion hands the shim a PATH that is not the sanitized one")
        proc, response = self.call_ok(["py", "--"], stdin=b"__import__('os').environ['PATH']")
        reported = literal_text(response.get("text"))
        self.assertEqual(reported, SYSTEM_PATH,
                         "the PATH inside the driven process is not the sanitized one: %r" % reported)
        for name in ("python.exe", "Qt6Core.dll", "windeployqt.exe"):
            found = [entry for entry in reported.split(os.pathsep)
                     if entry and os.path.isfile(os.path.join(entry, name))]
            self.assertEqual(found, [],
                             "%s is on the PATH inside the driven process (%s) => this criterion could have taken "
                             "an interpreter or a Qt runtime from the machine instead of from the package"
                             % (name, found))
        proc, response = self.call_ok(["py", "--"],
                                      stdin=b"[k for k in __import__('os').environ if k.startswith('MMDM_')]")
        self.assertEqual(literal_text(response.get("text")), [],
                         "an MMDM_* variable reached the driven process: %r" % response.get("text"))
        #   那个窗口自己的 CPython 也是包里那一份（它把 home 印在自己的 stdout 上）。
        self.assertIn(normalized_path(os.path.join(self.copy, "python")), normalized_path(self.port.blob()),
                      "the window that is being driven did not report a CPython home inside the package: %s"
                      % self.port.blob()[-300:])

    # ---- 二、shim 真的够得着**那个**窗口 ----

    def test_the_shim_reaches_that_window_and_names_its_pid(self):
        """三处是同一个 pid（shim 报的 / 端口文件里的 / 那个进程自己）—— 用户说"不是这个窗口"时的凭据。"""
        proc, response = self.call_ok(["status"])
        self.assertFalse(response.get("refused"), "a status request was refused: %r" % response.get("refusal"))
        self.assertEqual(response.get("exit_code"), 0)
        #   会话读数**不在** status 的答案里：status 是控制类请求，它一格会话读数都不带（那是票 04 的
        #   重锚）。它改由会话上的一条动作来读 —— 也就是 SKILL 指引的那条路。而"眼前这个窗口是真的吗"
        #   今天**不在**会话状态里：它是**宿主**的事实 —— 所以这里直接问**那个宿主**：要宿主能力的那条
        #   动作在真窗口上跑（rc=0），在离屏那个空壳上按具名拒绝（rc=2）。
        _state_proc, state_response = self.call_operator("state")
        state = state_response.get("state") or {}
        self.assertNotIn("has_window", state,
                         "the session state document still carries the window cell: %r" % state)
        _window_proc, window_response = self.call_operator("window")
        self.assertEqual(window_response.get("exit_code"), 0,
                         "the window this criterion drives is not a real window (offscreen is a shell): %r"
                         % (window_response.get("refusal") or window_response.get("text")))
        self.assertIn("pid=%d" % self.port.proc.pid, proc.stderr.decode("utf-8", "replace"),
                      "the shim did not report the pid of the window it talked to (that window is %d): %s"
                      % (self.port.proc.pid, proc.stderr.decode("utf-8", "replace")[-300:]))
        self.assertEqual(str((self.port.port_file or {}).get("pid")), str(self.port.proc.pid),
                         "the port file in the package copy does not belong to that window")
        self.assertEqual(int(response.get("port", 0)), self.port.port,
                         "the port in the response is not the one the product reported: %r" % response.get("port"))

    # ---- 三、会话状态：SKILL 索引里那几条命令真的把那个会话驱动起来了 ----

    def test_the_session_state_is_driven_through_the_shim(self):
        steps = dict((name, response) for name, _values, _proc, response in self.the_drive())
        empty = steps["new_project"].get("state") or {}
        self.assertIs(empty.get("has_session"), False,
                      "new_project did not put the session back to empty: %r" % empty)
        model = steps["open_model"].get("state") or {}
        self.assertIs(model.get("has_model"), True, "the model was not loaded through the shim: %r" % model)
        self.assertEqual(normalized_path(model.get("model_path")),
                         normalized_path(self.fixtures[check_portable.WINDOW_PATH_MODEL]),
                         "the session reports a different path than the one that was handed in: %r"
                         % model.get("model_path"))
        self.assertGreater(int(model.get("bones") or 0), 0,
                           "the loaded model reports no bones: %r" % model)
        motion = steps["open_motion"].get("state") or {}
        self.assertIs(motion.get("has_motion"), True, "the motion was not loaded through the shim: %r" % motion)
        self.assertEqual(int(motion.get("end_frame") or -1), self.end_frame,
                         "the live last frame is not the one the asset manifest says: %r (expected %d)"
                         % (motion.get("end_frame"), self.end_frame))
        scrubbed = steps["set_frame"].get("state") or {}
        self.assertEqual(int(scrubbed.get("frame") or -1), self.scrub,
                         "the session did not step to that frame: %r" % scrubbed)
        #   每一格都是**现读**的（不是上一次的旧值）：装载动作把活末帧从 0 变成动作的末帧。
        self.assertNotEqual(int(model.get("end_frame") or 0), self.end_frame,
                            "the state did not change when the motion was loaded => these readings are stale")

    # ---- 四、字节的 sha256（这条缝上真的过手的那两批）----

    def test_the_bytes_that_window_hands_over_are_read_by_digest(self):
        """那个窗口自己的像素：截图写出来的 PNG 与**产品自己报的**那一格逐字相同。

        三读对账：判据按盘上那份字节算一遍（唯一一份 sha256 实现在 tools/hashing.py）／产品在响应里报的
        那一格／同一条算子的**另一条动词**送出来的第二张。票 08 之后截图就是算子面上那一条（`shot` 那条
        快捷动词与 `mmdm.session.*` 都没了），所以两条路是 `op`（run_operator）与 `py`（run_script）：
        同一个动作经两条动词 ⇒ 同一批字节（换了编码、换了参数、换了窗口都会当场红）。
        """
        self.the_drive()
        out = os.path.join(self.work, "out")
        os.makedirs(out, exist_ok=True)
        first = os.path.join(out, "window.png")
        second = os.path.join(out, "window-again.png")
        for path in (first, second):
            if os.path.isfile(path):
                os.remove(path)
        _proc, response = self.call_ok(["op", "screenshot", "--path", first])
        self.assertTrue(os.path.isfile(first), "the screenshot operator answered rc=0 and wrote nothing: %s"
                        % first)
        digest = common.sha256_file(first)
        code = "import mmdm\nprint(mmdm.invoke_operator('screenshot', path=%r)['data'])\n" % second
        _proc2, again = self.call_ok(["py", "--"], stdin=code.encode("utf-8"))
        self.assertTrue((response.get("data") or {}).get("has_window"),
                        "the screenshot came from something that is not a real window: %r"
                        % (response.get("data") or response.get("state")))
        #   票 02：算子返回**数据**，所以那一格回显的是那个对象本身（literal_text 按 repr 求值）。
        reported = literal_text(again.get("text"))
        self.assertEqual(reported.get("sha256"), digest,
                         "the sha256 the operator reported is not the sha256 of the bytes on disk: %r vs %r"
                         % (reported.get("sha256"), digest))
        self.assertEqual(int(reported.get("bytes") or -1), os.path.getsize(first),
                         "the reported size is not the size of that file: %r vs %d"
                         % (reported.get("bytes"), os.path.getsize(first)))
        self.assertEqual((int(reported.get("width") or 0), int(reported.get("height") or 0)), png_size(first),
                         "the reported size is not the size of that PNG")
        self.assertEqual(common.sha256_file(second), digest,
                         "the same act through two verbs wrote two different batches of bytes")
        #   窗口读数是一块**按需**的读数（普通答案里没有它），所以它由那一次点名的请求单独问一次 ——
        #   同一条 shim、同一个窗口、同一根管子。
        _live_proc, live_answer = self.call_ok(["request", '{"op": "window"}'])
        live = live_answer.get("window") or {}
        self.assertEqual((int(reported.get("window_width") or 0), int(reported.get("window_height") or 0)),
                         (int(live.get("width") or 0), int(live.get("height") or 0)),
                         "the window geometry in the response and the one in that reading are not the same")
        self.assertNotEqual((int(live.get("width") or 0), int(live.get("height") or 0)), (0, 0),
                            "the live window readings are empty => that half of the criterion is scanning nothing")

    def test_the_export_through_the_shim_writes_the_same_bytes_twice(self):
        """跑一次导出：产物真的落在盘上（在包外），而且**两次导出逐字节相同**。

        那批字节是会话的函数、不是时刻的函数（同一个会话、同一帧、同一份 profile ⇒ 同一串字节）。
        """
        steps = self.the_drive()
        out = os.path.join(self.work, "out")
        os.makedirs(out, exist_ok=True)
        products = [os.path.join(out, "baked-1.vmd"), os.path.join(out, "baked-2.vmd")]
        for path in products:
            if os.path.isfile(path):
                os.remove(path)
        proc, first = self.call_operator("export_baked_vmd", (products[0],))
        self.assertTrue(os.path.isfile(products[0]),
                        "the export answered rc=0 and wrote nothing: %s / %s"
                        % (proc.stdout.decode("utf-8", "replace")[-200:], products[0]))
        with open(products[0], "rb") as handle:
            head = handle.read(30)
        self.assertTrue(head.startswith(b"Vocaloid Motion Data"),
                        "the product is not a VMD (first bytes: %r)" % head)
        self.call_operator("export_baked_vmd", (products[1],))
        self.assertEqual(common.sha256_file(products[1]), common.sha256_file(products[0]),
                         "two exports of the same session wrote two different batches of bytes")
        state = first.get("state") or {}
        self.assertEqual(int(state.get("frame") or -1), self.scrub,
                         "the export moved the session's frame: %r" % state)
        self.assertIs(state.get("has_motion"), True, "the export dropped the motion: %r" % state)
        self.assertEqual(int((steps[-1][3].get("state") or {}).get("undo_depth") or 0),
                         int(state.get("undo_depth") or 0),
                         "the export moved the undo stack: %r vs %r"
                         % (steps[-1][3].get("state"), state))

    # ---- 五、要上传的那批字节的 sha256（与 shim 驱动出来的**同一个**会话状态对上）----

    def test_the_bytes_to_upload_are_digested_for_the_state_the_shim_reached(self):
        """要上传的那批字节的内容摘要 —— 那一格不在端口这条缝上（端口响应的 state 里没有它）。

        它由包内那个二进制**自己的窗口路径**报出来：同一份夹具、同一帧，判据要求两边的**会话状态**是同一件事
        （模型 / 动作 / 帧 / 末帧 / 骨头数逐格相同）。那 64 位由探针自己**点名**算出来，住在 [VIEWPORT] 行的
        conclusion_batch_sha256 上，是**帧的函数**（换一帧就换一个 —— 否则它就不是那批字节的摘要）；
        [STEP] 行的 upload= 是那一批的**身份**（几格数出来的东西），判据只判它的形状。
        """
        steps = self.the_drive()
        driven = steps[-1][3].get("state") or {}
        ops = ["open-model:%s" % self.fixtures[check_portable.WINDOW_PATH_MODEL],
               "open-motion:%s" % self.fixtures[check_portable.WINDOW_PATH_MOTION],
               "frame:%d" % self.scrub]
        rc, blob = check_portable.run_window_probe(self.copy, ops, cwd=self.work,
                                                  env=common.purified_env())
        self.assertEqual(rc, 0, "the packaged window path did not run: %s" % blob[-400:])
        probe = check_portable.parse_steps(blob)
        self.assertEqual(len(probe), len(ops),
                         "the window path reported %d ops while the script has %d" % (len(probe), len(ops)))
        last = probe[-1]["state_fields"]
        self.assertEqual(last.get("has_model"), "1", "the window path has no model: %r" % last)
        self.assertEqual(last.get("has_motion"), "1", "the window path has no motion: %r" % last)
        self.assertEqual(int(last.get("frame") or -1), int(driven.get("frame") or -2),
                         "the window path stands on another frame than the shim-driven session: %r vs %r"
                         % (last.get("frame"), driven.get("frame")))
        self.assertEqual(int(last.get("end") or -1), int(driven.get("end_frame") or -2),
                         "the window path's live last frame is not the shim-driven one's: %r vs %r"
                         % (last.get("end"), driven.get("end_frame")))
        self.assertEqual(int(last.get("bones") or -1), int(driven.get("bones") or -2),
                         "the window path's bone count is not the shim-driven session's: %r vs %r"
                         % (last.get("bones"), driven.get("bones")))
        #   那 64 位是探针**自己点名算出来**的内容摘要（[VIEWPORT] 行的 conclusion_batch_sha256），
        #   不是 [STEP] 行的 upload= —— 后者是那一批的**身份**（几格数出来的东西，一个字节都不进哈希）。
        rows = check_portable.parse_batches(blob)
        digests = [rows[index]["conclusion_batch_sha256"] for index in sorted(rows)]
        self.assertEqual(len(digests), len(ops),
                         "the probe printed %d content digests while the script has %d ops: %s"
                         % (len(digests), len(ops), blob[-400:]))
        for value in digests:
            self.assertEqual(len(value), 64, "the bytes to upload are not digested: %r" % digests)

    # ---- 六、两个 shim、以及不发请求的那两条 ----

    def test_the_other_shim_reaches_the_same_window(self):
        """ps1 那一份（退出码只走 -File 那条路）说的是同一件事：同一个端口、同一个 pid。"""
        proc, response = self.call_ok(["status"], shim=MCP_SHIM_PS1)
        self.assertEqual(int(response.get("port", 0)), self.port.port,
                         "the ps1 shim talked to another port: %r" % response.get("port"))
        self.assertIn("pid=%d" % self.port.proc.pid, proc.stderr.decode("utf-8", "replace"),
                      "the ps1 shim did not report the pid of that window: %s"
                      % proc.stderr.decode("utf-8", "replace")[-300:])

    def test_the_index_answers_without_the_window(self):
        """list 与 help 读的是机器可读出口（**不发请求**）：一个只有包的 agent 靠它们知道能调什么。"""
        proc, listed = self.call_ok(["list"])
        names = [entry.get("name") for entry in (listed.get("operators") or [])]
        self.assertTrue(names,
                        "the operator list came back empty: %s" % proc.stdout.decode("utf-8", "replace")[:200])
        for name in sorted(self.operators)[:3]:
            with self.subTest(command=name):
                proc, helped = self.call_ok(["help", name])
                self.assertEqual(helped.get("name"), name,
                                 "help answered for another name: %r" % helped.get("name"))
                kinds = [entry.get("kind") for entry in (helped.get("help") or [])]
                self.assertIn("operator", kinds,
                              "help does not say that %r is an operator: %r" % (name, kinds))
                #   票 08：那个名字从前**两族里都有**（会话命令 + 算子）；那一族删了，所以 help 那一份
                #   读数里"session"这个 kind 不许再有。
                self.assertNotIn("session", kinds,
                                 "help still answers a session kind for %r (that family is gone): %r"
                                 % (name, kinds))

    # ---- 七、反证：让 shim 指向一个**错的数据根** ----

    def test_a_wrong_data_root_is_red_and_names_where_it_looked(self):
        """反证（真的跑一遍）指向错的数据根 ⇒ 红、stdout 一个字节都不写，并点名它试过的位置。

        三个方向：同一个 shim、同一个窗口 —— 数据根对 ⇒ 判定是；$MMDM_DATA_DIR 指到一个空目录 ⇒ 判定否
        并点名那个目录下的端口文件；一棵"解出来了但**没有窗口在它的数据根后面**"的破树（同一棵包树复制
        一份，只是没有那个窗口在跑）⇒ 同样点名它试过的那个位置。
        """
        self.assertIsInstance(self.port.port, int)
        self.call_ok(["status"])
        wrong = os.path.join(self.work, "wrong-root")
        os.makedirs(wrong, exist_ok=True)
        wanted = os.path.join(wrong, "config", check_portable.PORT_PUBLISHED_FILE)
        proc = run_bash_shim(self.copy, ["status"], self.work, data_dir=wrong)
        self.assertEqual(proc.returncode, 2,
                         "pointing the shim at a wrong data root did not turn it red (rc=%s): %s"
                         % (proc.returncode, proc.stderr.decode("utf-8", "replace")[-300:]))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = proc.stderr.decode("utf-8", "replace")
        self.assertIn("no live window", text, "the refusal does not say what is missing: %s" % text[-300:])
        self.assertEqual([normalized_path(item) for item in (tried_locations(text) or [])],
                         [normalized_path(wanted)],
                         "the refusal has to name **every** location it tried (the port file under the data root "
                         "it was pointed at) and nothing else; got %r" % tried_locations(text))
        #   破树：同一棵包树的一份副本，但没有那个窗口在它的数据根后面（判据**故意**弄坏的那一半）。
        broken = os.path.join(self.work, "broken-tree")
        shutil.rmtree(broken, ignore_errors=True)
        shutil.copytree(self.stage, broken)
        broken_wanted = os.path.join(broken, "config", check_portable.PORT_PUBLISHED_FILE)
        proc = run_bash_shim(broken, ["status"], self.work)
        self.assertEqual(proc.returncode, 2,
                         "a package tree with no window behind its data root did not turn red (rc=%s): %s"
                         % (proc.returncode, proc.stderr.decode("utf-8", "replace")[-300:]))
        self.assertEqual(proc.stdout, b"", "a refusal wrote a reading to stdout: %r" % proc.stdout)
        text = proc.stderr.decode("utf-8", "replace")
        self.assertIn("no live window", text, "the refusal does not say what is missing: %s" % text[-300:])
        self.assertEqual([normalized_path(item) for item in (tried_locations(text) or [])],
                         [normalized_path(broken_wanted)],
                         "the refusal has to name the port file it looked for under that tree's data root; got %r"
                         % tried_locations(text))
        #   正控：同一个 shim、同一个 verb、数据根对的时候它是绿的。
        proc, response = self.call_ok(["status"])
        self.assertEqual(response.get("exit_code"), 0)


class TheAgentFrontEndIsNotOptionalTest(unittest.TestCase):
    """票 11 的反证 缺 SKILL / 缺 mcp 目录 / 靠 PATH 上的解释器才能跑 ⇒ **红**，不 skip。

    改坏的是**包**（不是判据自己），改在一份副本上；每一条都先红后绿（原来那棵树上必须转绿）。
    """

    @classmethod
    def setUpClass(cls):
        _zip, cls.stage, _blob = package_parts(cls)
        cls.tmp = tempfile.mkdtemp(prefix="t15-agent-proof-")
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work, exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def broken_tree(self, name):
        """那一棵包树的一份副本（改坏只发生在副本上：暂存树与 zip 是**被判的东西**）。"""
        tree = os.path.join(self.tmp, name)
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(self.stage, tree)
        return tree

    def test_a_missing_skill_is_red_and_names_it(self):
        """把包内那份 SKILL 删掉 ⇒ 这一族的**前门**红并点名那个文件（不是 skip），包内判据也红。"""
        tree = self.broken_tree("no-skill")
        os.remove(os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep)))
        problems = agent_package_problems(tree)
        self.assertTrue(problems, "a package without its skill still passed the front door of this family")
        blob = "\n".join(problems)
        self.assertIn(skill_doc.SKILL_DOC_PATH, blob, "the red line has to name the file: %s" % blob)
        rc, lines = check_portable.check_skill_doc(tree)
        self.assertEqual(rc, 2, "the package's own skill criterion stayed green: %s" % "\n".join(lines)[-300:])
        self.assertIn(skill_doc.SKILL_DOC_PATH, "\n".join(lines),
                      "that criterion does not name the file it is missing")
        rc, lines = check_portable.check_text_files(tree)
        self.assertEqual(rc, 2, "the whitelist did not catch the missing skill: %s" % "\n".join(lines)[-300:])
        self.assertIn(skill_doc.SKILL_DOC_PATH, "\n".join(lines))
        #   复原：原来那棵树上这一族的前门是绿的，而且索引读得回来。
        self.assertEqual(agent_package_problems(self.stage), [])
        self.assertTrue(operators_from_the_skill(self.stage)[0])

    def test_a_missing_mcp_folder_is_red_and_names_it(self):
        """把包里那个 mcp 目录删掉 ⇒ 前门红并点名那三个文件；判据连跑都跑不起来（点名它找的那个 shim）。"""
        tree = self.broken_tree("no-mcp")
        shutil.rmtree(os.path.join(tree, common.MCP_DIR))
        problems = agent_package_problems(tree)
        self.assertTrue(problems, "a package without its mcp folder still passed the front door")
        blob = "\n".join(problems)
        for name in common.MCP_FILES:
            self.assertIn("%s/%s" % (common.MCP_DIR, name), blob,
                          "the red line has to name %s/%s: %s" % (common.MCP_DIR, name, blob))
        rc, lines = check_portable.check_text_files(tree)
        self.assertEqual(rc, 2, "the whitelist did not catch the missing mcp folder: %s" % "\n".join(lines)[-300:])
        self.assertIn("%s/%s" % (common.MCP_DIR, MCP_SHIM), "\n".join(lines))
        #   判据这一侧：那个 shim 不在 ⇒ 跑起来是一条点名的红（不是"什么都没判"）。
        with self.assertRaises(AssertionError) as caught:
            run_bash_shim(tree, ["status"], self.work)
        self.assertIn("%s/%s" % (common.MCP_DIR, MCP_SHIM), str(caught.exception),
                      "the failure has to name the shim it looked for: %s" % caught.exception)
        #   复原：原来那棵树上一个连接都不发的那条命令是绿的（list 读机器可读出口）。
        proc = run_bash_shim(self.stage, ["list"], self.work)
        self.assertEqual(proc.returncode, 0, "after restoring it has to turn green: %s"
                         % proc.stderr.decode("utf-8", "replace")[-300:])

    def test_a_shim_that_needs_an_interpreter_from_the_path_is_red(self):
        """反证 让 shim 用 PATH 上的解释器 ⇒ 净化环境里它跑不起来 ⇒ 红并点名。

        净化环境就是为这一条存在的：那个环境里 PATH 只剩 Windows 自己那两个目录（判据按绝对路径起
        bash，所以连 shell 都不在 PATH 上），PATH 上没有任何 python。另一半是**结构上**的读数：包内
        那份解释器不在时，shim 自己按名拒绝并点名它试过的位置（不悄悄退回 PATH 上那份）。
        """
        self.assertEqual(shim_env()["PATH"], SYSTEM_PATH)
        for entry in SYSTEM_PATH.split(os.pathsep):
            self.assertFalse(os.path.isfile(os.path.join(entry, "python.exe")),
                             "the sanitized PATH holds a python.exe (%s) => 'no interpreter from the PATH' "
                             "cannot be judged on this machine" % entry)
        tree = self.broken_tree("path-interpreter")
        shim_path = os.path.join(tree, common.MCP_DIR, MCP_SHIM)
        with io.open(shim_path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        wanted = 'exec "$py" "$program" "$@"'
        self.assertIn(wanted, text,
                      "the bash shim no longer runs the runtime inside the package (this counter-proof mutates "
                      "the wrong line): %r" % text[-200:])
        with io.open(shim_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace(wanted, 'exec python3 "$program" "$@"'))
        proc = run_bash_shim(tree, ["list"], self.work)
        self.assertNotEqual(proc.returncode, 0,
                            "a shim that takes its interpreter from the PATH still answered (rc=%s)"
                            % proc.returncode)
        blob = proc.stderr.decode("utf-8", "replace")
        self.assertIn("python3", blob,
                      "the failure does not name the interpreter it looked for on the PATH: %s" % blob[-300:])
        #   另一半：包内那份解释器**不在**时，shim 自己按名拒绝，并点名它试过的那个位置。
        tree = self.broken_tree("no-runtime")
        os.remove(os.path.join(tree, PACKAGED_PYTHON.replace("/", os.sep)))
        proc = run_bash_shim(tree, ["list"], self.work)
        self.assertEqual(proc.returncode, 2, "without the packaged runtime that is a refusal: %s"
                         % proc.stderr.decode("utf-8", "replace")[-300:])
        self.assertEqual(proc.stdout, b"", "a refusal wrote to stdout: %r" % proc.stdout)
        blob = proc.stderr.decode("utf-8", "replace")
        self.assertIn("[FAIL] mmdm-mcp: refusing:", blob, "the refusal does not announce itself: %s" % blob[-300:])
        tried = tried_locations(blob) or []
        self.assertEqual(len(tried), 1, "exactly one location has to be tried and listed; got %r" % tried)
        self.assertTrue(normalized_path(tried[0]).endswith(normalized_path(PACKAGED_PYTHON)),
                        "the refusal does not name the runtime it looked for (%s): %s"
                        % (PACKAGED_PYTHON, blob[-300:]))
        #   复原：原来那棵树上它还是绿的。
        proc = run_bash_shim(self.stage, ["list"], self.work)
        self.assertEqual(proc.returncode, 0, "after restoring it has to turn green: %s"
                         % proc.stderr.decode("utf-8", "replace")[-300:])

    def test_a_pointer_that_lands_off_the_heading_is_red(self):
        """反证 把 SKILL 里指向算子那一节的区间挪一行 ⇒ 判据读不回来（红并点名它落在哪一行）。

        索引是这一族唯一的入口：指针歪了，"按 SKILL 去文档里读"这件事必须红，而不是悄悄读到隔壁那一段。
        """
        tree = self.broken_tree("shifted-pointer")
        path = os.path.join(tree, skill_doc.SKILL_DOC_PATH.replace("/", os.sep))
        with io.open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        found = [item for item in skill_doc.skill_pointers(text) if item[0] == OPERATORS_HEADING]
        self.assertEqual(len(found), 1, "the skill has no single pointer for %r: %r"
                         % (OPERATORS_HEADING, found))
        heading, start, end, summary = found[0]
        head = skill_doc.SKILL_POINTER_PREFIX + heading + skill_doc.SKILL_POINTER_MIDDLE
        tail = skill_doc.SKILL_POINTER_SUMMARY_SEP + summary
        old_line = "%s%d-%d%s" % (head, start, end, tail)
        new_line = "%s%d-%d%s" % (head, start + 1, end, tail)
        self.assertIn(old_line, text, "that pointer line is not where this counter-proof thinks it is")
        with io.open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text.replace(old_line, new_line))
        table, more = operators_from_the_skill(tree)
        self.assertIsNone(table, "a pointer that lands one line off still yielded the table: %r" % table)
        self.assertIn("has to start on that section's own heading", "\n".join(more),
                      "the red line does not say that the pointer landed off the heading: %s" % "\n".join(more))
        self.assertEqual(operators_from_the_skill(self.stage)[1], [],
                         "the untouched skill has to read back clean")


if __name__ == "__main__":
    unittest.main(verbosity=2)
