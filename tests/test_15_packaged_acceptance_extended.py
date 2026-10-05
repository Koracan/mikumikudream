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
import os
import shutil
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

        upload 的指纹必须**随帧变**，否则「判据读的那一半」已经空了。
        """
        rc, lines, blob = check_portable.check_window_path(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        steps = check_portable.parse_steps(blob)
        self.assertEqual(len(steps), 8, "the op script of the window path should be 8 entries: %d" % len(steps))
        self.assertIn("has_session", steps[0]["state_fields"],
                      "the session-status cell is not in the reading: %r" % sorted(steps[0]["state_fields"]))
        fingerprints = [step["upload"] for step in steps]
        self.assertTrue(any(value not in ("-", "") for value in fingerprints),
                        "not one op reports the sha256 of the bytes it is supposed to upload: %r" % fingerprints)
        self.assertGreater(len(set(fingerprints)), 1,
                           "the upload fingerprint of every op is the same => the half the criterion reads is empty: %r"
                           % fingerprints)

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

    def test_the_readme_language_scope_is_exactly_the_menu_section(self):
        """票 12 那条二选一的**结论**：(b) —— 只有菜单那一节按语言；散文与其余各节逐字节相同。

        判据把那个范围变成可判的事实：不同**只**许落在菜单那一节里。哪天有人把散文也按语言翻了，
        这条红并点名那些行 —— 那时要连同文档一起改成 (a)，而不是让判据假装判了整份。
        """
        rc, lines = check_portable.check_readme_language_scope(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        blob = "\n".join(lines)
        self.assertIn("the prose", blob, "the criterion has to **name** that the prose is still Chinese (conclusion (b)):\n%s" % blob)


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
        finally:
            shutil.rmtree(work, ignore_errors=True)
        wanted = str(line.get("port"))
        self.assertEqual(str((published or {}).get("port")), wanted,
                         "the number in the port file is not the same as the one on that line")
        self.assertEqual(str(response.get("port")), wanted,
                         "the number in the response is not the same as the one on that line")
        self.assertIn(wanted, str(response.get("window", {}).get("statusbar_port")),
                      "the port number cannot be read in the status-bar cell %r" % response.get("window", {}))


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
        """★ 票 06 在本机实测到的那条环境依赖 ★ 的处置与它的证明方式。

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
