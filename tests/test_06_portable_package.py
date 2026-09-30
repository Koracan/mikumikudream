#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 06/07/08/09/10：便携包本身 —— 组装与清单、许可随包、逐字节可复现、净化环境验收、反证集。

为什么这五票放在一个模块里：它们的**缝**是同一份产物（`build/dist/…-portable.zip`）。
分开写会变成五个各自打一次包的模块，而真正要判的是同一棵树上的五组判据。

四组判据，每一组都有**会失败的路径**（都在本文件里真的跑）：

  * 清单与布局（06）：清单逐条 sha256、文件集合恰好相等、版本三处一致、zip 里单层目录、
    构建产物被 gitignore 覆盖（`git check-ignore`）；
  * 许可（07）：三份全文 + PSF 全文（从运行时里原样搬）+ 源码获取途径 + 每个组件在
    `THIRD_PARTY_NOTICES` 里都有条目；**反证**：把 notices 里的 Qt 改掉 ⇒ 判据红；
  * 可复现（08）：连打两次同哈希；改一个字节不同哈希；**不参与判据**的改动（把每个文件的
    mtime 推后）必须**仍然同哈希**（这是"固定 mtime"那条真的生效的证据）；解压后逐文件 sha256 与清单一致；
  * 净化环境验收（09）：zip 解到**仓库外**、剥掉 PATH 上的 Qt/Python、清空所有 `MMDM_*`、
    cwd 不在仓库里 —— CLI 自检 + 一次**完整烘焙**（输入拷到干净区）+ GUI 无头冒烟 + GUI 真的出图；
  * 窗口路径（★ 票 06 ★）：**净化环境**里真的点一遍菜单（导入 PMX → 导入 VMD → 擦洗 →
    存/读工程 → 新建），判会话状态与"要上传的那批字节"的 sha256；包内 README 的"怎么用"那一节
    与**那个二进制自己**报的菜单清单逐字一致（导入 / 擦洗 / 存盘那几件事用户照着做就行）；
  * 反证集（10）：删必需 DLL / 把构建机绝对路径改回去 / 改名 python314.dll / 换运行时版本 /
    两次打包同哈希、改一字节不同哈希 / 改一个**不影响判据**的东西必须仍然绿；
    票 06 追加两条：README 那一节删掉一条必须红 / 窗口路径那条判据真的把那个 exe 跑起来。
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import check_portable          # noqa: E402
import deploy_crt              # noqa: E402
import deploy_qt               # noqa: E402
import pack_portable           # noqa: E402
import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
import python_embed            # noqa: E402
import verify_qt               # noqa: E402

#: 净化环境验收用的输入（**拷到仓库外之后**才喂给产品）：一个模型 + 一个动作。
FIXTURE_MODEL = "single-body-drop.pmx"
FIXTURE_MOTION = "single-body-drop.vmd"
FIXTURES = os.path.join(ROOT, "assets", "fixtures")


def package_parts(testcase):
    """（zip 路径, 暂存目录）—— 整批只打一次包。"""
    zip_path, stage, blob = support.package_once(testcase)
    return zip_path, stage, blob


def copy_stage(stage):
    """把包树复制一份到临时目录，**保留顶层目录名**（zip 的条目名里带着它，名字本身进字节）。

    返回（临时目录, 包根）。要直接喂 write_zip 时用 zip_root(包根)，因为它的 root 参数要的是
    包根的**父目录**（条目名是 <name>/<rel> 那种形态）。
    """
    tmp = tempfile.mkdtemp(prefix="t06-copy-")
    parent = os.path.join(tmp, "stage")
    os.makedirs(parent)
    copy = os.path.join(parent, os.path.basename(stage))
    shutil.copytree(stage, copy)
    return tmp, copy


def zip_root(copy):
    return os.path.dirname(copy)


def manifest_paths(copy):
    """（条目名, 相对路径）—— 与真包同一套名字。"""
    name = os.path.basename(copy)
    return [name + "/" + rel for rel in common.walk_files(copy)]


class TheManifestAndLayoutTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def test_the_whole_judgement_is_green(self):
        rc, lines, _manifest = check_portable.check_tree(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_zip_has_exactly_one_top_level_directory(self):
        with zipfile.ZipFile(self.zip) as archive:
            names = archive.namelist()
        self.assertTrue(names, "空 zip")
        tops = {name.split("/", 1)[0] for name in names}
        self.assertEqual(len(tops), 1, "zip 里必须只有一层目录：%r" % sorted(tops))
        self.assertEqual(tops.pop(), pack_portable.package_name(common.project_version()))
        self.assertNotIn("manifest.json", names, "清单必须在那一层目录**里面**")

    def test_the_version_is_the_same_in_three_places(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        project = common.project_version()
        version, blob = common.exe_version_line(os.path.join(self.stage, common.CLI_PACKAGE_NAME))
        self.assertEqual(manifest["package"]["version"], project)
        self.assertEqual(version, project, blob)
        self.assertIn("MikuMikuDream %s (tool version)" % project, manifest["tool"]["version_line"])

    def test_the_two_entry_points_are_at_the_root(self):
        for name in (common.GUI_PACKAGE_NAME, common.CLI_PACKAGE_NAME):
            self.assertTrue(os.path.isfile(os.path.join(self.stage, name)), name)
        self.assertEqual(dict(common.EXE_MAP)[common.GUI_BUILD_NAME], common.GUI_PACKAGE_NAME,
                         "GUI 的构建名到包内名必须是一处映射（别在别处再拼一次）")

    def test_the_cli_does_not_link_qt(self):
        qt_root = support.require_qt(self)
        rc, lines = deploy_qt.cli_is_qt_free(os.path.join(self.stage, common.CLI_PACKAGE_NAME),
                                            qt_root)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_artifacts_are_gitignored(self):
        proc = subprocess.run(["git", "check-ignore", "-v", self.zip], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(proc.returncode, 0,
                         "打包产物必须被 .gitignore 覆盖（没覆盖 ⇒ 它会被误提交）：%s"
                         % (proc.stdout + proc.stderr))
        self.assertIn("build", (proc.stdout or "").replace("\\", "/"))
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertNotIn("build/dist", (status.stdout or "").replace("\\", "/"),
                         "打包产物不许出现在 git status 里")

    def test_the_manifest_has_no_wall_clock_time(self):
        """★ 可复现性 ★ 清单里不许有生成时间（它一进去 zip 就不是逐字节可复现的）。"""
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        with open(os.path.join(self.stage, common.MANIFEST_NAME), encoding="utf-8") as handle:
            text = handle.read()
        for needle in ("generated_at", "build_time", "timestamp", "packed_at"):
            self.assertNotIn(needle, text, "清单里不许有 %r" % needle)
        # 注意**不要**拿"年份字串"当针：清单里有 source.commit_time（那次提交的时间），
        # 那不是打包时刻，两次打包必然一样，所以它不违反可复现性（实测踩过这个误判）。
        self.assertIn(manifest["source"]["commit"], text,
                      "清单记的是**源码提交**（可复现的一部分），不是打包时刻")
        self.assertEqual(manifest["reproducible"]["zip_mtime"], "1980-01-01T00:00:00")

    def test_the_build_info_lives_outside_the_package(self):
        info = os.path.join(support.DIST, pack_portable.package_name(common.project_version())
                            + ".build-info.json")
        self.assertTrue(os.path.isfile(info), "生成时间那几个字段要住在包外：%s" % info)
        data = common.read_json(info)
        self.assertIn("generated_at", data)
        self.assertEqual(data["zip"]["sha256"], common.sha256_file(self.zip))


class ThePackerRefusesToShipABrokenTreeTest(unittest.TestCase):
    """★ 票 06 的指定反证 ★ 暂存目录里少一个必需文件 ⇒ 打包**失败**，而不是产出一个残缺的 zip。

    "残缺的包比没有包更坏"：判据必须在**打 zip 之前**跑完，而且失败时 dist 里一个字节都不许留。
    """

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def test_a_missing_required_file_stops_the_zip_from_existing(self):
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(os.path.join(copy, "platforms", "qwindows.dll"))
            dist = os.path.join(tmp, "dist")
            rc, blob, zip_path = support.run_pack(stage_root=zip_root(copy), dist=dist,
                                                 extra=["--from-stage"])
            self.assertNotEqual(rc, 0, "残缺的暂存目录竟然打出了包：\n%s" % blob)
            self.assertIn("platforms/qwindows.dll", blob,
                          "红的话里必须点名缺的是哪一个：\n%s" % blob)
            self.assertFalse(os.path.exists(zip_path), "残缺的暂存目录不该产出 zip：%s" % zip_path)
            leftovers = os.listdir(dist) if os.path.isdir(dist) else []
            self.assertEqual(leftovers, [], "残缺的暂存目录不该在 dist 里留下任何东西：%r" % leftovers)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TheLicensesTravelWithThePackageTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def test_every_component_is_declared_and_the_psf_text_is_kept(self):
        rc, lines = check_portable.check_licenses(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))
        packaged = os.path.join(self.stage, "python", "LICENSE.txt")
        copy = os.path.join(self.stage, "licenses", "Python-PSF-LICENSE.txt")
        self.assertTrue(os.path.isfile(packaged), "PSF-2.0 要求保留运行时自带的 LICENSE.txt")
        self.assertEqual(common.sha256_file(packaged), common.sha256_file(copy),
                         "licenses/ 里那份必须是**同一份**（不另抄）")

    def test_the_qt_source_offer_is_present(self):
        offer = os.path.join(self.stage, "licenses", "Qt-SOURCE-OFFER.txt")
        with open(offer, encoding="utf-8") as handle:
            text = handle.read()
        for needle in ("qtbase", "qt.io", "sha256", verify_qt.QT_VERSION):
            self.assertIn(needle, text, "Qt 源码获取途径里必须讲到 %r" % needle)

    def test_the_user_readme_is_present(self):
        readme = os.path.join(self.stage, common.README_NAME)
        with open(readme, encoding="utf-8") as handle:
            text = handle.read()
        for needle in (common.GUI_PACKAGE_NAME, common.CLI_PACKAGE_NAME, "licenses/", "manifest.json",
                       "--data-dir"):
            self.assertIn(needle, text, "面向用户的 README 必须讲到 %r" % needle)

    def test_dropping_a_component_from_the_notices_turns_the_judge_red(self):
        """★ 票 07 的指定反证 ★ 把 notices 里的 Qt 改掉 ⇒ 断言必须红并点名。"""
        tmp, copy = copy_stage(self.stage)
        try:
            notices = os.path.join(copy, "licenses", "THIRD_PARTY_NOTICES")
            with open(notices, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
            with open(notices, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace("Qt", "Qx"))
            rc, lines = check_portable.check_licenses(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn("THIRD_PARTY_NOTICES", blob)
            self.assertIn("Qt", blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TheZipIsByteReproducibleTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def repack(self, stage, dist, extra=()):
        rc, blob, zip_path = support.run_pack(stage_root=os.path.dirname(stage), dist=dist,
                                              extra=list(extra) + ["--from-stage"])
        return rc, blob, zip_path

    def test_two_packing_runs_produce_the_same_bytes(self):
        """★ 票 08 的主钉 ★ 同一份暂存目录连打两次 ⇒ sha256 必须相同。"""
        tmp = tempfile.mkdtemp(prefix="t08-repack-")
        try:
            rc, blob, again = self.repack(self.stage, tmp)
            self.assertEqual(rc, 0, blob)
            self.assertEqual(common.sha256_file(self.zip), common.sha256_file(again),
                             "两次打包的字节不同 ⇒ 不是可复现的：%s vs %s" % (self.zip, again))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_touching_every_mtime_does_not_change_the_bytes(self):
        """不参与判据的改动（mtime 全部推后）⇒ **必须仍然同哈希**（固定 mtime 真的生效）。"""
        tmp, copy = copy_stage(self.stage)
        try:
            stamp = 1000000000
            for rel in common.walk_files(copy):
                os.utime(os.path.join(copy, rel.replace("/", os.sep)), (stamp, stamp))
            out = os.path.join(tmp, "touched.zip")
            digest = common.write_zip(zip_root(copy), out, manifest_paths(copy))
            self.assertEqual(digest, common.sha256_file(self.zip),
                             "改了 mtime 就变了字节 ⇒ 「固定 mtime」没生效（打包脚本没管住 zip 的日期）")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_one_flipped_byte_changes_the_bytes_and_the_judgement(self):
        """★ 票 08 的指定反证 ★ 改一个字节 ⇒ 哈希不同，而且清单的 sha256 判据也红。"""
        tmp, copy = copy_stage(self.stage)
        try:
            target = os.path.join(copy, "Qt6Core.dll")
            with open(target, "r+b") as handle:
                handle.seek(2048)
                byte = handle.read(1)
                handle.seek(2048)
                handle.write(bytes([byte[0] ^ 0xFF]))
            out = os.path.join(tmp, "flipped.zip")
            digest = common.write_zip(zip_root(copy), out, manifest_paths(copy))
            self.assertNotEqual(digest, common.sha256_file(self.zip),
                                "改了一个字节而 zip 的哈希没变 ⇒ 判据看不见内容")
            rc, lines, _manifest = check_portable.check_tree(copy, dumpbin=False)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn("sha256", blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_extracted_tree_matches_the_manifest_file_by_file(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        for entry in manifest["files"]:
            full = os.path.join(self.stage, entry["path"].replace("/", os.sep))
            self.assertEqual(common.sha256_file(full), entry["sha256"], entry["path"])
            self.assertEqual(os.path.getsize(full), entry["size"], entry["path"])


class TheCleanExtractAcceptanceTest(unittest.TestCase):
    """★ 票 09 ★ 解到仓库外、净化环境、cwd 不在仓库里 —— 它必须真的能用。"""

    @classmethod
    def setUpClass(cls):
        cls.zip, _stage, _blob = package_parts(cls)
        cls.clean = support.CLEAN_ROOT
        cls.pkg = support.unpack_to(cls.zip, cls.clean)
        cls.inbox = os.path.join(cls.clean, "in")
        cls.outbox = os.path.join(cls.clean, "out")
        shutil.rmtree(cls.inbox, ignore_errors=True)
        shutil.rmtree(cls.outbox, ignore_errors=True)
        os.makedirs(cls.inbox, exist_ok=True)
        for name in (FIXTURE_MODEL, FIXTURE_MOTION):
            source = os.path.join(FIXTURES, name)
            if not os.path.isfile(source):
                raise unittest.SkipTest("验收要的 fixture 不在：%s" % source)
            shutil.copyfile(source, os.path.join(cls.inbox, name))

    def cli(self):
        return os.path.join(self.pkg, common.CLI_PACKAGE_NAME)

    def gui(self):
        return os.path.join(self.pkg, common.GUI_PACKAGE_NAME)

    def test_the_environment_really_is_clean(self):
        env = support.purified_env()
        self.assertEqual([name for name in env if name.startswith("MMDM_")], [])
        for needle in ("qt", "Python", ".dsh"):
            self.assertNotIn(needle, env["PATH"], "净化后的 PATH 不该含 %r：%s" % (needle, env["PATH"]))
        self.assertFalse(os.path.normcase(self.clean).startswith(os.path.normcase(ROOT)),
                         "验收必须在**仓库外**：%s" % self.clean)

    def test_the_cli_self_checks_run_without_anything_installed(self):
        proc = support.run_in(self, [self.cli(), "--version"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("MikuMikuDream %s" % common.project_version(), blob)

        proc = support.run_in(self, [self.cli(), "--python-info"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: portable", blob,
                      "运行时必须来自包内 python/（不是本机装的）：\n%s" % blob)
        self.assertIn(common.PYTHON_DIR, blob)

        proc = support.run_in(self, [self.cli(), "--data-dir"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(os.path.normcase(self.pkg),
                         os.path.normcase(self.data_root(blob)),
                         "可写的解压位置 ⇒ 数据应当跟着包走：\n%s" % blob)

    @staticmethod
    def data_root(blob):
        for line in blob.splitlines():
            if line.startswith("[INFO] data root:"):
                return line.split(":", 1)[1].strip()
        return None

    def test_a_full_bake_runs_on_inputs_brought_from_outside(self):
        proc = support.run_in(self, [self.cli(), "bake",
                                     "--model", os.path.join(self.inbox, FIXTURE_MODEL),
                                     "--motion", os.path.join(self.inbox, FIXTURE_MOTION),
                                     "--output-dir", self.outbox,
                                     "--start", "0", "--end", "3"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[OK] bake", blob)
        produced = os.listdir(self.outbox)
        self.assertTrue(any(name.endswith("_baked.vmd") for name in produced), produced)
        self.assertIn("manifest.json", produced)
        baked = [name for name in produced if name.endswith("_baked.vmd")][0]
        self.assertGreater(os.path.getsize(os.path.join(self.outbox, baked)), 0)

    def test_the_run_read_nothing_from_the_repository(self):
        """路径审计：产物与日志里都不许出现仓库根（净化 + cwd 在仓库外是前提）。"""
        self.assertTrue(os.path.isdir(self.outbox), "先跑烘焙")
        manifest_path = os.path.join(self.outbox, "manifest.json")
        if not os.path.isfile(manifest_path):
            self.test_a_full_bake_runs_on_inputs_brought_from_outside()
        with open(manifest_path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        self.assertNotIn(ROOT.replace("\\", "/"), text.replace("\\", "/"),
                         "烘焙清单里出现了仓库路径 ⇒ 它读了仓库里的东西")
        self.assertIn(self.clean.replace("\\", "/").lower(),
                      text.replace("\\", "/").lower(),
                      "清单里的输入应当全部在干净区里：\n%s" % text[:600])

    def test_the_gui_smoke_test_builds_the_whole_widget_tree(self):
        proc = support.run_in(self, [self.gui(), "--smoke-test"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("platform=offscreen", blob)
        self.assertIn("Qt build %s" % verify_qt.QT_VERSION, blob,
                      "包里的 Qt 必须正是 pin 的那一份：\n%s" % blob)

    # ---------------------------------------------------------------- 窗口路径（★ 票 06 ★）
    def test_the_window_path_walks_the_menu_in_the_purified_environment(self):
        """★ 票 06 ★ 净化环境里真的走一遍窗口路径：导入 PMX → 导入 VMD → 擦洗 → 存/读工程 → 新建。

        判据在 tools/check_portable.py 的 check_window_path()：它跑的是**解压出来的那个**
        MikuMikuDream.exe（--window-probe），cwd 与输入都在**仓库外、包外**，而且用的是
        **菜单项**（trigger:mmdm_action_*）—— 判的就是"点得动"（上半轮从包验收底下走过去的那件事）。

        它会就地打三类字据（原始输出在票面里）：① 导入之后 has_model=1 has_motion=1 且
        **活末帧 == 动作末帧**；② 擦洗 ⇒ **要上传的那批字节的 sha256 变**；
        ③ 工程文件 存 → 读 ⇒ **同一帧的上传字节逐字相同**。
        """
        work = os.path.join(self.clean, "window-path")
        shutil.rmtree(work, ignore_errors=True)
        ops = check_portable.window_path_ops(os.path.join(work, "in"),
                                             os.path.join(work, "out", "window-path.project.json"), 1)
        for needle in ("trigger:mmdm_action_import_pmx_vmd", "trigger:mmdm_action_save_project",
                       "trigger:mmdm_action_open_project", "trigger:mmdm_action_new_project"):
            self.assertIn(needle, ops,
                          "窗口路径必须从**菜单项**触发（不是绕开菜单的旁路）：%r 不在 %r 里"
                          % (needle, ops))
        rc, lines, blob = check_portable.check_window_path(self.pkg, work_root=work)
        self.assertEqual(rc, 0, "\n".join(lines) + "\n\n---- 探针原始输出 ----\n" + blob)
        self.assertIn("platform=offscreen", blob,
                      "净化环境（QT_QPA_PLATFORM 不在 PATH 环境里）走的应当是无头那条路：\n%s" % blob)
        self.assertNotIn(ROOT.replace("\\", "/"), blob.replace("\\", "/"),
                         "窗口路径那条判据读了仓库里的东西：\n%s" % blob)
        self.assertTrue(os.path.isfile(os.path.join(work, "out", "window-path.project.json")),
                        "「保存工程」那一项没有把文件写到包外的工作目录里")
        # 菜单项的清单**只有一份**（app_actions()）：README 的那一节是按它生成的，这里再用**同一次**
        # 探针输出把两者对账（不许手抄两份 —— 抄了就不会红）。
        rc, more = check_portable.check_readme_walkthrough(
            self.pkg, actions=check_portable.parse_actions(blob))
        self.assertEqual(rc, 0, "\n".join(more))

    def test_the_window_path_refuses_to_bring_its_inputs_from_inside_the_package(self):
        """失败路径①：工作目录落在**包里面** ⇒ 判据必须红并点名（输入不许从包里读）。"""
        inside = os.path.join(self.pkg, "window-path-inside")
        rc, lines, _blob = check_portable.check_window_path(self.pkg, work_root=inside)
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, blob)
        self.assertIn("输入就从包里/仓库里读了", blob)

    def test_the_window_path_is_red_not_skipped_when_the_gui_exe_is_missing(self):
        """失败路径②：一棵**没有**那个 exe 的树 ⇒ 红（不许把"跑不起来"当成 skip / 当成没有这一条）。"""
        tmp = tempfile.mkdtemp(prefix="t06-no-gui-")
        try:
            copy = os.path.join(tmp, "pkg")
            os.makedirs(copy)
            with open(os.path.join(copy, common.README_NAME), "w", encoding="utf-8") as handle:
                handle.write("（一棵没有 MikuMikuDream.exe 的树）\n")
            rc, lines, _blob = check_portable.check_window_path(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn(common.GUI_PACKAGE_NAME, blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_gui_really_renders_a_picture(self):
        shot = os.path.join(self.clean, "shot.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = support.run_in(self, [self.gui(), "--screenshot", shot,
                                     "--screenshot-size", "640x480"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(shot), "没出图：\n%s" % blob)
        width, height = png_size(shot)
        self.assertEqual((width, height), (640, 480),
                         "PNG 的宽高必须等于请求的尺寸（不是「进程没崩」就算出图）")
        self.assertIn("nonblank=true", blob, "一片纯色不算出图：\n%s" % blob)
        colors = [int(token.split("=")[1]) for token in blob.split() if token.startswith("colors=")]
        self.assertTrue(colors and colors[0] > 8,
                        "颜色数太少，画面基本是纯色（colors=%r）：\n%s" % (colors, blob))


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def png_size(path):
    """读 PNG 的 IHDR 宽高（不引第三方库：判据要能在任何机器上跑）。"""
    with open(path, "rb") as handle:
        data = handle.read(33)
    if data[:8] != PNG_MAGIC:
        raise AssertionError("这不是 PNG：%s" % path)
    if data[12:16] != b"IHDR":
        raise AssertionError("PNG 的第一个块不是 IHDR：%s" % path)
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return width, height


class TheCounterProofSetTest(unittest.TestCase):
    """★ 票 10 ★ 把"这条验收会不会失败"变成一组跑得起来、先红后绿的证据。

    每条都是：在**副本**上做一次改动 ⇒ 判据必须红并点名 ⇒ 换成没改的副本 ⇒ 必须转绿。
    """

    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def assert_red_then_green(self, mutate, needle, dumpbin=False):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines, _manifest = check_portable.check_tree(copy, dumpbin=dumpbin)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "反证必须红：%s\n%s" % (needle, blob))
            self.assertIn(needle, blob, "红的话里必须点名 %r：\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines, _manifest = check_portable.check_tree(copy, dumpbin=dumpbin)
            self.assertEqual(rc, 0, "没改的副本必须转绿：\n%s" % "\n".join(lines))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_1_deleting_a_required_dll(self):
        """反证①：删掉一个必需 DLL ⇒ 红，且点名缺的是哪一个。"""
        self.assert_red_then_green(
            lambda copy: os.remove(os.path.join(copy, "platforms", "qwindows.dll")),
            "platforms/qwindows.dll")

    def test_proof_2_the_baked_absolute_path_comes_back(self):
        """反证②：把 MMDM_PYTHON_HOME 改回绝对路径 ⇒ 「包里没有构建机绝对路径」红。

        怎么"改回去"：拿**开发构建**的那个 exe（它烘着编译期的 home）换掉包里那个 ——
        那就是"改回绝对路径"这件事本身，不是模拟一个像它的东西。
        """
        dev = os.path.join(ROOT, "build", common.CLI_BUILD_NAME)
        if not os.path.isfile(dev):
            self.skipTest("开发构建的 %s 不在（它才有烘进去的绝对路径）：%s" % (common.CLI_BUILD_NAME, dev))
        needles = check_portable.local_needles()
        self.assertTrue(any("AppData" in needle or "Python" in needle for needle in needles),
                        "针里必须包含「会被烘进去的那条 home」：%s" % needles)
        def swap_in_the_dev_exe(copy):
            """换 exe **并且**同步清单里它的大小与 sha256 —— 反证只许改被测的那一件事。

            实测：只换 exe 时判据先卡在「mmdm.exe 的大小对不上」，红得不是地方（那是**另一条**
            判据），"包里有没有构建机绝对路径"这条根本没被走到。
            """
            target = os.path.join(copy, common.CLI_PACKAGE_NAME)
            shutil.copyfile(dev, target)
            manifest_file = os.path.join(copy, common.MANIFEST_NAME)
            manifest = common.read_json(manifest_file)
            for entry in manifest["files"]:
                if entry["path"] == common.CLI_PACKAGE_NAME:
                    entry["size"] = os.path.getsize(target)
                    entry["sha256"] = common.sha256_file(target)
            with open(manifest_file, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")

        self.assert_red_then_green(swap_in_the_dev_exe, "构建机的绝对路径")

    def test_proof_3_renaming_python_314_dll(self):
        """反证③：把包里的 python314.dll 改名 ⇒ 红（证明依赖的是包内那一份）。"""
        def rename(copy):
            os.replace(os.path.join(copy, python_embed.dll_name()),
                       os.path.join(copy, "python313.dll"))
        self.assert_red_then_green(rename, python_embed.dll_name())

    def test_proof_4_swapping_the_runtime_version(self):
        """反证④：换掉运行时版本 ⇒ 与 pin 的一致性断言红（两条独立来源对账）。"""
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines = python_embed.check_package_runtime(copy, expect="0.0.0")
            blob = "\n".join(lines)
            self.assertEqual(rc, 1, blob)
            self.assertIn("0.0.0", blob)
            self.assertIn(python_embed.VERSION, blob,
                          "红的话里要**同时**有 DLL 自称的版本与期望的版本：\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = python_embed.check_package_runtime(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_proof_5_two_packs_agree_and_one_byte_differs(self):
        """反证⑤：两次打包同哈希；改一字节不同哈希（细的版本在 TheZipIsByteReproducibleTest）。"""
        tmp = tempfile.mkdtemp(prefix="t10-hash-")
        try:
            rc, blob, again = support.run_pack(stage_root=os.path.dirname(self.stage), dist=tmp,
                                               extra=["--from-stage"])
            self.assertEqual(rc, 0, blob)
            self.assertEqual(common.sha256_file(again), common.sha256_file(self.zip))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_6_the_acceptance_is_not_blind_to_a_missing_plugin(self):
        """★ 反证的行为版 ★ 删掉 platforms/qoffscreen.dll ⇒ 净化环境的无头 GUI **跑不起来**。

        这条与"判据红"不同：它证明**验收本身**（真的跑起来、真的出图）在缺文件时会失败，
        而不是靠"清单说它该在"。
        """
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(os.path.join(copy, "platforms", "qoffscreen.dll"))
            env = support.purified_env()
            proc = subprocess.run([os.path.join(copy, common.GUI_PACKAGE_NAME), "--smoke-test"],
                                  cwd=tmp, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=900)
            blob = proc.stdout + proc.stderr
            self.assertNotEqual(proc.returncode, 0,
                                "少了 offscreen 平台插件，无头 GUI 竟然还能跑起来？\n%s" % blob)
            self.assertIn("offscreen", blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # ---------------------------------------------------------------- ★ 票 06 ★
    def test_proof_7_deleting_a_line_from_the_readme_walkthrough_turns_the_judge_red(self):
        """★ 票 06 的指定反证 ★ 从包内 README 的那一节里删掉一条 ⇒ 红，并点名**那一项**。

        对账的两边**同一份来源**：README 那一节是打包时按**这个二进制自己**报的 app_actions()
        生成的（跑 --window-probe 读回来），判据再把两者逐字比 —— 手抄两份的话，这里删掉一条
        根本不会红（那正是"写了就算"）。
        """
        tmp, copy = copy_stage(self.stage)
        try:
            actions, more = check_portable.packaged_actions(copy)
            self.assertTrue(actions, "读不到包内那个 exe 报的菜单清单：\n%s" % "\n".join(more))
            label = actions[-1]["label"]
            check_portable.strip_walkthrough_bullet(copy, label)
            rc, lines = check_portable.check_readme_walkthrough(copy, actions=actions)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn(label, blob, "红的话里必须点名少了哪一项：\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check_portable.check_readme_walkthrough(self.stage)
        self.assertEqual(rc, 0, "没动过的包树必须转绿：\n%s" % "\n".join(lines))

    def test_proof_8_the_window_path_criterion_really_runs_the_binary(self):
        """★ 票 06 ★ 窗口路径那条判据**真的跑那棵树里的 exe**：踩掉无头平台插件 ⇒ 红且点名。

        （"菜单是死项"那一种形态由票面的反证 A 打：把包里那个 exe 换成注掉一处 connect 的构建 ⇒
        探针点名**那个菜单项**、判据红。这里打的是"这条判据不是只在读文件"：它真的把那个 exe 跑起来。）
        """
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(os.path.join(copy, "platforms", "qoffscreen.dll"))
            rc, lines, _blob = check_portable.check_window_path(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn("offscreen", blob, "红的话里必须点名那个平台插件：\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
