#!/usr/bin/env python3
"""削过（票 13）：原来这里还判随包文本怎么写（Qt 源码要约的四个词、README 的五个词、README 走查里删一段要红）、GUI smoke 的 key widgets=15/15、自检的三截输出（--version / --python-info / --data-dir）、窗口路径那三条与「缺插件的 smoke」。随包文本的写法归票 04；自检后两截分别由 test_01_python_home 与 test_05_portable_data 判；窗口路径由 test_15 判（带自己的正控与反证）；缺一个平台插件与那条窗口路径的反证是同一件坏事；再打一次包比摘要与 TheZipIsByteReproducibleTest 那一条重复。留下的是包里的事实：清单、sha256、白名单两向、字节可复现、许可与四个反证。重新立的条件：包里有一件事实不再由上面任何一条判。

第二轮（误咬表）：又删了 3 条（三处版本号那句 `MikuMikuDream <v> (tool version)`、zip 的 1980 纪元、proof_12 的合成读数）。重新立的条件：包里某件事实不再由整树判定 + 六条反证判。"""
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
from run_all import block      # noqa: E402

FIXTURE_MODEL = "single-body-drop.pmx"
FIXTURE_MOTION = "single-body-drop.vmd"
FIXTURES = os.path.join(ROOT, "assets", "fixtures")


def package_parts(testcase):
    zip_path, stage, blob = support.package_once(testcase)
    return zip_path, stage, blob


def copy_stage(stage):
    tmp = tempfile.mkdtemp(prefix="t06-copy-")
    parent = os.path.join(tmp, "stage")
    os.makedirs(parent)
    copy = os.path.join(parent, os.path.basename(stage))
    shutil.copytree(stage, copy)
    return tmp, copy


def zip_root(copy):
    return os.path.dirname(copy)


def manifest_paths(copy):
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
        self.assertTrue(names, "empty zip")
        tops = {name.split("/", 1)[0] for name in names}
        self.assertEqual(len(tops), 1, "the zip must have exactly one top level directory: %r" % sorted(tops))
        self.assertEqual(tops.pop(), pack_portable.package_name(common.project_version()))
        self.assertNotIn("manifest.json", names, "the manifest must be inside that directory level")

    def test_the_two_entry_points_are_at_the_root(self):
        for name in (common.GUI_PACKAGE_NAME, common.CLI_PACKAGE_NAME):
            self.assertTrue(os.path.isfile(os.path.join(self.stage, name)), name)
        self.assertEqual(dict(common.EXE_MAP)[common.GUI_BUILD_NAME], common.GUI_PACKAGE_NAME,
                         "the build name of the GUI to its name inside the package has to be one single mapping (do not assemble it again somewhere else)")

    def test_the_cli_does_not_link_qt(self):
        qt_root = support.require_qt(self)
        rc, lines = deploy_qt.cli_is_qt_free(os.path.join(self.stage, common.CLI_PACKAGE_NAME),
                                            qt_root)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_artifacts_are_gitignored(self):
        proc = subprocess.run(["git", "check-ignore", "-v", self.zip], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0,
                         "the packaged products must be covered by .gitignore (not covered means they can be committed by accident): %s"
                         % (proc.stdout + proc.stderr))
        self.assertIn("build", (proc.stdout or "").replace("\\", "/"))
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", errors="replace")
        self.assertNotIn("build/dist", (status.stdout or "").replace("\\", "/"),
                         "the packaged products must not show up in git status")

    def test_the_build_info_lives_outside_the_package(self):
        info = os.path.join(support.DIST, pack_portable.package_name(common.project_version())
                            + ".build-info.json")
        self.assertTrue(os.path.isfile(info), "the generation-time fields have to live outside the package: %s" % info)
        data = common.read_json(info)
        self.assertIn("generated_at", data)
        self.assertEqual(data["zip"]["sha256"], common.sha256_file(self.zip))


class ThePackerRefusesToShipABrokenTreeTest(unittest.TestCase):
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
            self.assertNotEqual(rc, 0, "an incomplete stage directory produced a package anyway:\n%s" % blob)
            self.assertIn("platforms/qwindows.dll", blob,
                          "the red has to name which one is missing:\n%s" % blob)
            self.assertFalse(os.path.exists(zip_path), "an incomplete stage directory must not produce a zip: %s" % zip_path)
            leftovers = os.listdir(dist) if os.path.isdir(dist) else []
            self.assertEqual(leftovers, [], "an incomplete stage directory must leave nothing behind in dist: %r" % leftovers)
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
        self.assertTrue(os.path.isfile(packaged), "PSF-2.0 requires keeping the LICENSE.txt that ships with the runtime")
        self.assertEqual(common.sha256_file(packaged), common.sha256_file(copy),
                         "the one in licenses/ must be the very same file (not a second copy)")

class TheZipIsByteReproducibleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def repack(self, stage, dist, extra=()):
        rc, blob, zip_path = support.run_pack(stage_root=os.path.dirname(stage), dist=dist,
                                              extra=list(extra) + ["--from-stage"])
        return rc, blob, zip_path

    def test_two_packing_runs_produce_the_same_bytes(self):
        tmp = tempfile.mkdtemp(prefix="t08-repack-")
        try:
            rc, blob, again = self.repack(self.stage, tmp)
            self.assertEqual(rc, 0, blob)
            self.assertEqual(common.sha256_file(self.zip), common.sha256_file(again),
                             "the bytes of the two packing runs differ => it is not reproducible: %s vs %s" % (self.zip, again))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_the_extracted_tree_matches_the_manifest_file_by_file(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        for entry in manifest["files"]:
            full = os.path.join(self.stage, entry["path"].replace("/", os.sep))
            self.assertEqual(common.sha256_file(full), entry["sha256"], entry["path"])
            self.assertEqual(os.path.getsize(full), entry["size"], entry["path"])


class TheCleanExtractAcceptanceTest(unittest.TestCase):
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
                raise unittest.SkipTest("the fixture the acceptance needs is not there: %s" % source)
            shutil.copyfile(source, os.path.join(cls.inbox, name))

    def cli(self):
        return os.path.join(self.pkg, common.CLI_PACKAGE_NAME)

    def gui(self):
        return os.path.join(self.pkg, common.GUI_PACKAGE_NAME)

    def test_the_environment_really_is_clean(self):
        env = support.purified_env()
        self.assertEqual([name for name in env if name.startswith("MMDM_")], [])
        for needle in ("qt", "Python", ".dsh"):
            self.assertNotIn(needle, env["PATH"], "the purified PATH must not hold %r: %s" % (needle, env["PATH"]))
        self.assertFalse(os.path.normcase(self.clean).startswith(os.path.normcase(ROOT)),
                         "the acceptance must run **outside the repository**: %s" % self.clean)

    @staticmethod
    def data_root(blob):
        for line in blob.splitlines():
            if line.startswith("[INFO] data root:"):
                return line.split(":", 1)[1].strip()
        return None

    def test_the_unpacked_command_line_program_really_is_a_host(self):
        rc, lines = check_portable.check_the_windowless_host_in_a_purified_env(
            self.pkg, work_root=os.path.join(self.clean, "host-path"))
        self.assertEqual(rc, 0, "\n".join(lines))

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
        self.assertTrue(os.path.isdir(self.outbox), "run the bake first")
        manifest_path = os.path.join(self.outbox, "manifest.json")
        if not os.path.isfile(manifest_path):
            self.test_a_full_bake_runs_on_inputs_brought_from_outside()
        with open(manifest_path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        self.assertNotIn(ROOT.replace("\\", "/"), text.replace("\\", "/"),
                         "a repository path showed up in the bake manifest => it read something out of the repository")
        self.assertIn(self.clean.replace("\\", "/").lower(),
                      text.replace("\\", "/").lower(),
                      "the inputs in the manifest must all be in the clean area:\n%s" % text[:600])

    def test_the_gui_really_renders_a_picture(self):
        shot = os.path.join(self.clean, "shot.png")
        if os.path.exists(shot):
            os.remove(shot)
        proc = support.run_in(self, [self.gui(), "--screenshot", shot,
                                     "--screenshot-size", "640x480"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(shot), "no picture was produced:\n%s" % blob)
        width, height = png_size(shot)
        self.assertEqual((width, height), (640, 480),
                         "the width and height of the PNG must equal the requested size (producing an image is not 'the process did not crash')")
        self.assertIn("nonblank=true", blob, "a flat single colour does not count as a picture:\n%s" % blob)
        colors = [int(token.split("=")[1]) for token in blob.split() if token.startswith("colors=")]
        self.assertTrue(colors and colors[0] > 8,
                        "too few colours, the picture is basically flat (colors=%r):\n%s" % (colors, blob))


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def png_size(path):
    with open(path, "rb") as handle:
        data = handle.read(33)
    if data[:8] != PNG_MAGIC:
        raise AssertionError("this is not a PNG: %s" % path)
    if data[12:16] != b"IHDR":
        raise AssertionError("the first chunk of the PNG is not IHDR: %s" % path)
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    return width, height


class TheCounterProofSetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def assert_red_then_green(self, mutate, needle, dumpbin=False):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines, _manifest = check_portable.check_tree(copy, dumpbin=dumpbin)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the counter-evidence has to be red: %s\n%s" % (needle, blob))
            self.assertIn(needle, blob, "the red has to name %r:\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines, _manifest = check_portable.check_tree(copy, dumpbin=dumpbin)
            self.assertEqual(rc, 0, "the untouched copy has to turn green:\n%s" % "\n".join(lines))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_1_deleting_a_required_dll(self):
        self.assert_red_then_green(
            lambda copy: os.remove(os.path.join(copy, "platforms", "qwindows.dll")),
            "platforms/qwindows.dll")

# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("the-manifest-and-the-layout",
              "这 6 条只**读**交过来的那份 zip 与 stage：整棵树过一遍判定、顶层目录那一条、"
              "两个入口的位置、链接行里没有 Qt、git 忽略那一条、生成期信息在包外。一条都不写那棵树"
              "（git 那条带 --no-optional-locks，连 index 都不刷），也没有自己的临时目录 —— 与另外"
              "四块不相交。票 13 这两轮删了「三处版本号」那条（钉 version_line 的拼法）与「manifest "
              "里没有时刻」那条（钉 zip 的 1980 纪元这个选定值）。",
              TheManifestAndLayoutTest.test_the_whole_judgement_is_green,
              TheManifestAndLayoutTest.test_the_zip_has_exactly_one_top_level_directory,
              TheManifestAndLayoutTest.test_the_two_entry_points_are_at_the_root,
              TheManifestAndLayoutTest.test_the_cli_does_not_link_qt,
              TheManifestAndLayoutTest.test_the_artifacts_are_gitignored,
              TheManifestAndLayoutTest.test_the_build_info_lives_outside_the_package),

        block("the-licenses-and-the-packer-refusal",
              "许可那 1 条读 stage 里的许可清单；打包脚本拒绝打坏树那 1 条先把 stage 复制到自己的 "
              "tempfile.mkdtemp 下、再往它自己那个 dist 里打 —— 两条路各自一份副本、各自的输出目录，"
              "与另外四块不相交。票 13 删了许可那条的内部写法反证（在一份副本里删掉一个通知）：它弄坏"
              "的是那份声明的形状，坏法与红输出记在票面注入 R8。",
              TheLicensesTravelWithThePackageTest.test_every_component_is_declared_and_the_psf_text_is_kept,
              ThePackerRefusesToShipABrokenTreeTest.test_a_missing_required_file_stops_the_zip_from_existing),

        block("the-zip-is-byte-reproducible",
              "字节可复现那 2 条：每一条自己开一个 tempfile.mkdtemp（重打一次的 dist、解出来的那份树"
              "各在自己的目录里，摘要只和交过来的那份 zip 比），交过来的 zip 与 stage 只读。"
              "票 13 删了改 mtime 与翻一个字节那两条：前者是同一条判据的第二次读数，后者弄坏的是自己"
              "那份副本的字节（坏法与红输出记在票面注入 R2）。",
              TheZipIsByteReproducibleTest.test_two_packing_runs_produce_the_same_bytes,
              TheZipIsByteReproducibleTest.test_the_extracted_tree_matches_the_manifest_file_by_file),

        block("the-clean-extract-acceptance",
              "净化环境那 5 条共用**一个**解包现场（$TEMP 下解出来的那棵树与它自己的 in / out 两个"
              "盒子），所以它们必须同块：其中「这一次没从仓库里读」读的就是同块那次烘焙写下的那一份"
              "manifest。它与另外四块不相交 —— 那个根只有这一块写，交过来的 zip 只读。"
              "「只用外部输入跑一次 bake」那条是「没从仓库里读」的前提（它读的就是同块那次烘焙写下的那一份"
              "manifest），按裁定 A 与它成对留着：两条共用同一个解包现场。",
              TheCleanExtractAcceptanceTest.test_the_environment_really_is_clean,
              TheCleanExtractAcceptanceTest.test_the_unpacked_command_line_program_really_is_a_host,
              TheCleanExtractAcceptanceTest.test_a_full_bake_runs_on_inputs_brought_from_outside,
              TheCleanExtractAcceptanceTest.test_the_run_read_nothing_from_the_repository,
              TheCleanExtractAcceptanceTest.test_the_gui_really_renders_a_picture),

        block("proof-a-deleted-dll",
              "反证把 stage 复制两份到自己的 tempfile.mkdtemp 下（一份删掉一个必需的 dll、一份原样），"
              "各自过一遍判定。坏法是产品级的（盘上少一个文件），留在票面这一行；另外五条反证（烘焙"
              "路径、python dll 改名、运行时系列、数据根、窗口路径）弄坏的是副本里的声明或清单形状，"
              "按裁定 A 删掉。与另外四块不相交。",
              TheCounterProofSetTest.test_proof_1_deleting_a_required_dll),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
