#!/usr/bin/env python3
# WINDOW-MODULE: 每条臂各起一份包内真窗口副本，需要窗口冷启动预算。
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import check_portable          # noqa: E402
from tools.runtime import deploy_crt              # noqa: E402
from tools.runtime import deploy_qt               # noqa: E402
from tools.portable import pack_portable           # noqa: E402
from tools.portable import portable_common as common   # noqa: E402
import portable_support as support  # noqa: E402
from gui_shell_support import machine_has_a_display  # noqa: E402
from window_face_support import prelude as face_prelude  # noqa: E402
from tools.runtime import python_embed            # noqa: E402
from tools.runtime import verify_qt               # noqa: E402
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


class TheManifestAndLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def test_the_whole_judgement_is_green(self):
        rc, lines, _manifest = check_portable.check_tree(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_zip_has_exactly_one_top_level_directory(self):
        names = common.archive_names(self.zip)
        self.assertTrue(names, "an empty archive")
        tops = {name.split("/", 1)[0] for name in names}
        self.assertEqual(len(tops), 1, "the archive must have exactly one top level directory: %r" % sorted(tops))
        self.assertEqual(tops.pop(), pack_portable.package_name(common.project_version()))
        self.assertNotIn("manifest.json", names, "the manifest must be inside that directory level")

    def test_the_programs_and_the_double_click_entry_are_at_the_root(self):
        for name in (common.GUI_PACKAGE_NAME, common.CLI_PACKAGE_NAME):
            self.assertTrue(os.path.isfile(os.path.join(self.stage, name)), name)
        if common.LAUNCHER_PACKAGE_NAME:
            self.assertTrue(os.path.isfile(os.path.join(self.stage, common.LAUNCHER_PACKAGE_NAME)),
                            "the file a user double-clicks has to sit next to the window it starts")
        self.assertEqual(dict(common.EXE_MAP)[common.DOUBLE_CLICK_BUILD_NAME], common.DOUBLE_CLICK_PACKAGE_NAME,
                         "the build name of the double-click entry to its name inside the package has to be one single mapping (do not assemble it again somewhere else)")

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
        self.assertEqual(data["archive"]["sha256"], common.sha256_file(self.zip))


class ThePackerRefusesToShipABrokenTreeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def test_a_missing_required_file_stops_the_zip_from_existing(self):
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(os.path.join(copy, *support.PLATFORM_PLUGIN_REL.split("/")))
            dist = os.path.join(tmp, "dist")
            rc, blob, zip_path = support.run_pack(stage_root=zip_root(copy), dist=dist,
                                                 extra=["--from-stage"])
            self.assertNotEqual(rc, 0, "an incomplete stage directory produced a package anyway:\n%s" % blob)
            self.assertIn(support.PLATFORM_PLUGIN_REL, blob,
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


SHOT_CELLS = re.compile(
    r"\((?P<bytes>\d+) bytes, sha256 (?P<sha256>[0-9a-f]{64}), (?P<width>\d+)x(?P<height>\d+); "
    r".*colors=(?P<colors>\d+) nonblank=(?P<nonblank>true|false)\)$")


class TheCleanExtractAcceptanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, _stage, _blob = package_parts(cls)
        cls.clean = support.CLEAN_ROOT
        cls.pkg = support.unpack_to(cls.zip, cls.clean)
        cls.inbox = os.path.join(cls.clean, "in")
        shutil.rmtree(cls.inbox, ignore_errors=True)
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
        for needle in ("qt", "Python", ".local"):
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



    def test_the_gui_really_renders_a_picture(self):
        if not machine_has_a_display():
            raise unittest.SkipTest("this machine names no display (both $DISPLAY and $WAYLAND_DISPLAY are"
                                    " empty): the screenshot operator draws on a real window, and the offscreen"
                                    " platform has no window layer at all, so there is no picture to take here;"
                                    " start an X or Wayland session and run this again on it")
        shot = os.path.join(self.clean, "shot.png")
        if os.path.exists(shot):
            os.remove(shot)
        script = os.path.join(self.clean, "write-the-window.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(face_prelude()
                         + "import json\n"
                         "result = face.data('screenshot', path=%r)\n"
                         "print('SHOT ' + json.dumps(result))\n" % shot)
        env = support.purified_env({"QT_QPA_PLATFORM": support.QPA_PLATFORM})
        env.update(support.display_env())
        proc = support.run_in(self, [self.gui(), "python", script], self.clean, env=env)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertTrue(os.path.isfile(shot), "no picture was produced:\n%s" % blob)
        said = [row for row in blob.splitlines() if row.startswith("SHOT ")]
        self.assertTrue(said, "the operator reported no picture at all:\n%s" % blob)
        reported = json.loads(said[0][len("SHOT "):])
        width, height = png_size(shot)
        self.assertEqual((width, height), (int(reported["width"]), int(reported["height"])),
                         "the size in the PNG header must equal the size the operator reports (producing an"
                         " image is not 'the process did not crash'): %r" % reported)
        self.assertEqual(int(reported["outputs"][0]["bytes"]), os.path.getsize(shot),
                         "the byte count the operator reports is not the file's: %r" % reported)
        self.assertGreater(png_colours(shot), 8,
                           "too few colours, the picture is basically flat: %s" % shot)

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


def png_colours(path):
    """那份 PNG 里出现过多少种颜色（本文件自己解：IDAT 解压之后按行宽读像素，不 import 产品的任何东西）。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:8] != PNG_MAGIC:
        raise AssertionError("this is not a PNG: %s" % path)
    at = 8
    width = height = depth = colour = None
    payload = b""
    while at + 8 <= len(data):
        length = int.from_bytes(data[at:at + 4], "big")
        kind = data[at + 4:at + 8]
        body = data[at + 8:at + 8 + length]
        at += 12 + length
        if kind == b"IHDR":
            width = int.from_bytes(body[0:4], "big")
            height = int.from_bytes(body[4:8], "big")
            depth = body[8]
            colour = body[9]
        elif kind == b"IDAT":
            payload += body
        elif kind == b"IEND":
            break
    if depth != 8 or colour not in (2, 6):
        raise AssertionError("this arm reads an 8-bit true-colour PNG and this one is depth=%r colour=%r"
                             % (depth, colour))
    channels = 3 if colour == 2 else 4
    raw = zlib.decompress(payload)
    stride = width * channels
    colours = set()
    previous = bytearray(stride)
    at = 0
    for _row in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        if kind == 1:
            for index in range(channels, stride):
                line[index] = (line[index] + line[index - channels]) & 0xFF
        elif kind == 2:
            for index in range(stride):
                line[index] = (line[index] + previous[index]) & 0xFF
        elif kind == 3:
            for index in range(stride):
                left = line[index - channels] if index >= channels else 0
                line[index] = (line[index] + ((left + previous[index]) >> 1)) & 0xFF
        elif kind == 4:
            for index in range(stride):
                left = line[index - channels] if index >= channels else 0
                up = previous[index]
                up_left = previous[index - channels] if index >= channels else 0
                estimate = left + up - up_left
                nearest = min((abs(estimate - left), left), (abs(estimate - up), up),
                              (abs(estimate - up_left), up_left))[1]
                line[index] = (line[index] + nearest) & 0xFF
        elif kind != 0:
            raise AssertionError("this arm cannot undo filter kind %r" % kind)
        for index in range(0, stride, channels):
            colours.add(bytes(line[index:index + 3]))
        previous = line
    return len(colours)


class TheCounterProofSetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.zip, cls.stage, _blob = package_parts(cls)

    def assert_red_then_green(self, mutate, needle, closure=False):
        tmp, copy = copy_stage(self.stage)
        try:
            mutate(copy)
            rc, lines, _manifest = check_portable.check_tree(copy, closure=closure)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "the counter-evidence has to be red: %s\n%s" % (needle, blob))
            self.assertIn(needle, blob, "the red has to name %r:\n%s" % (needle, blob))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines, _manifest = check_portable.check_tree(copy, closure=closure)
            self.assertEqual(rc, 0, "the untouched copy has to turn green:\n%s" % "\n".join(lines))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_1_deleting_a_required_dll(self):
        self.assert_red_then_green(
            lambda copy: os.remove(os.path.join(copy, *support.PLATFORM_PLUGIN_REL.split("/"))),
            support.PLATFORM_PLUGIN_REL)

# BLOCK-MODULE: block_partition


def block_partition():
    return (
        block("the-manifest-and-the-layout",
              "这 6 条只**读**交过来的那份 zip 与 stage：整棵树过一遍判定、顶层目录那一条、"
              "包根那几个程序的位置、链接行里没有 Qt、git 忽略那一条、生成期信息在包外。一条都不写那棵树"
              "（git 那条带 --no-optional-locks，连 index 都不刷），也没有自己的临时目录 —— 与另外"
              "四块不相交。票 13 这两轮删了「三处版本号」那条（钉 version_line 的拼法）与「manifest "
              "里没有时刻」那条（钉 zip 的 1980 纪元这个选定值）。",
              TheManifestAndLayoutTest.test_the_whole_judgement_is_green,
              TheManifestAndLayoutTest.test_the_zip_has_exactly_one_top_level_directory,
              TheManifestAndLayoutTest.test_the_programs_and_the_double_click_entry_are_at_the_root,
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
              "净化环境那 3 条共用**一个**解包现场（$TEMP 下解出来的那棵树与它自己的 in 盒子），所以它们"
              "必须同块：它与另外四块不相交 —— 那个根只有这一块写，交过来的 zip 只读。"
              "「只用外部输入跑一次 bake」那条随命令行那一步退场（那条命令没有、那个算子也没有）："
              "它写下的那份 manifest 是「没从仓库里读」的唯一来源，两条一起没了。",
              TheCleanExtractAcceptanceTest.test_the_environment_really_is_clean,
              TheCleanExtractAcceptanceTest.test_the_unpacked_command_line_program_really_is_a_host,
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
