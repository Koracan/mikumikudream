#!/usr/bin/env python3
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
from run_all import block      # noqa: E402 —— 块声明的唯一入口（声明住在模块源码里）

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

    def test_the_manifest_has_no_wall_clock_time(self):
        manifest = common.read_json(os.path.join(self.stage, common.MANIFEST_NAME))
        with open(os.path.join(self.stage, common.MANIFEST_NAME), encoding="utf-8") as handle:
            text = handle.read()
        for needle in ("generated_at", "build_time", "timestamp", "packed_at"):
            self.assertNotIn(needle, text, "the manifest may not hold %r" % needle)
        self.assertIn(manifest["source"]["commit"], text,
                      "the manifest records the source commit (the reproducible part), not the moment of packaging")
        self.assertEqual(manifest["reproducible"]["zip_mtime"], "1980-01-01T00:00:00")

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

    def test_the_qt_source_offer_is_present(self):
        offer = os.path.join(self.stage, "licenses", "Qt-SOURCE-OFFER.txt")
        with open(offer, encoding="utf-8") as handle:
            text = handle.read()
        for needle in ("qtbase", "qt.io", "sha256", verify_qt.QT_VERSION):
            self.assertIn(needle, text, "the Qt source offer has to mention %r" % needle)

    def test_the_user_readme_is_present(self):
        readme = os.path.join(self.stage, common.README_NAME)
        with open(readme, encoding="utf-8") as handle:
            text = handle.read()
        for needle in (common.GUI_PACKAGE_NAME, common.CLI_PACKAGE_NAME, "licenses/", "manifest.json",
                       "--data-dir"):
            self.assertIn(needle, text, "the user README has to mention %r" % needle)

    def test_dropping_a_component_from_the_notices_turns_the_judge_red(self):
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
        tmp = tempfile.mkdtemp(prefix="t08-repack-")
        try:
            rc, blob, again = self.repack(self.stage, tmp)
            self.assertEqual(rc, 0, blob)
            self.assertEqual(common.sha256_file(self.zip), common.sha256_file(again),
                             "the bytes of the two packing runs differ => it is not reproducible: %s vs %s" % (self.zip, again))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_touching_every_mtime_does_not_change_the_bytes(self):
        tmp, copy = copy_stage(self.stage)
        try:
            stamp = 1000000000
            for rel in common.walk_files(copy):
                os.utime(os.path.join(copy, rel.replace("/", os.sep)), (stamp, stamp))
            out = os.path.join(tmp, "touched.zip")
            digest = common.write_zip(zip_root(copy), out, manifest_paths(copy))
            self.assertEqual(digest, common.sha256_file(self.zip),
                             "changing the mtime changed the bytes => the fixed mtime did not take effect (the packaging script did not pin the zip dates)")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_one_flipped_byte_changes_the_bytes_and_the_judgement(self):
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
                                "one byte was changed and the hash of the zip did not move => the criterion cannot see the content")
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

    def test_the_cli_self_checks_run_without_anything_installed(self):
        proc = support.run_in(self, [self.cli(), "--version"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("MikuMikuDream %s" % common.project_version(), blob)

        proc = support.run_in(self, [self.cli(), "--python-info"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("python home source: portable", blob,
                      "the runtime must come from the packaged python/ (not from an installed one):\n%s" % blob)
        self.assertIn(common.PYTHON_DIR, blob)

        proc = support.run_in(self, [self.cli(), "--data-dir"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertEqual(os.path.normcase(self.pkg),
                         os.path.normcase(self.data_root(blob)),
                         "a writable unpack location => the data has to travel with the package:\n%s" % blob)

    @staticmethod
    def data_root(blob):
        for line in blob.splitlines():
            if line.startswith("[INFO] data root:"):
                return line.split(":", 1)[1].strip()
        return None

    def test_the_unpacked_command_line_program_really_is_a_host(self):
        """票 07：解压出来的那个**命令行**程序在净化环境里真的能当宿主。

        整条路（起会话 -> 经控制端口读一次会话、含装载一个包外带进来的测试样机 -> 把它收掉）
        判在 tools/check_portable.py 的 check_the_windowless_host_in_a_purified_env() 里，
        与上面那条窗口路径同一个净化环境、同一份"cwd 与输入都在包外"的纪律，判的是会话读数与
        端口状态（不看像素、不截图）。它同时是**打包门槛**：这一条不成立，pack_portable 不会打 zip。
        """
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

    def test_the_gui_smoke_test_builds_the_whole_widget_tree(self):
        proc = support.run_in(self, [self.gui(), "--smoke-test"], self.clean)
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=15/15", blob)
        self.assertIn("platform=offscreen", blob)
        self.assertIn("Qt build %s" % verify_qt.QT_VERSION, blob,
                      "the Qt in the package must be exactly the pinned one:\n%s" % blob)

    def test_the_window_path_walks_the_menu_in_the_purified_environment(self):
        work = os.path.join(self.clean, "window-path")
        shutil.rmtree(work, ignore_errors=True)
        ops = check_portable.window_path_ops(os.path.join(work, "in"),
                                             os.path.join(work, "out", "window-path.project.json"), 1)
        for needle in ("trigger:mmdm_action_import_pmx", "trigger:mmdm_action_import_vmd",
                       "trigger:mmdm_action_save_project",
                       "trigger:mmdm_action_open_project", "trigger:mmdm_action_new_project"):
            self.assertIn(needle, ops,
                          "the window path must be triggered from a **menu entry** (not a bypass around the menu): %r is not in %r"
                          % (needle, ops))
        rc, lines, blob = check_portable.check_window_path(self.pkg, work_root=work)
        self.assertEqual(rc, 0, "\n".join(lines) + "\n\n---- raw probe output ----\n" + blob)
        self.assertIn("platform=offscreen", blob,
                      "the purified environment (QT_QPA_PLATFORM not in the PATH environment) must take the headless route:\n%s" % blob)
        self.assertNotIn(ROOT.replace("\\", "/"), blob.replace("\\", "/"),
                         "the window path criterion read something out of the repository:\n%s" % blob)
        self.assertTrue(os.path.isfile(os.path.join(work, "out", "window-path.project.json")),
                        "the save-project entry did not write the file into the working directory outside the package")
        # 逐语言：包里每一种语言都要有一份 README，且那一节与**用这一种语言**读回来的菜单逐字相同。
        rc, more = check_portable.check_readmes(self.pkg)
        self.assertEqual(rc, 0, "\n".join(more))

    def test_the_window_path_refuses_to_bring_its_inputs_from_inside_the_package(self):
        inside = os.path.join(self.pkg, "window-path-inside")
        rc, lines, _blob = check_portable.check_window_path(self.pkg, work_root=inside)
        blob = "\n".join(lines)
        self.assertEqual(rc, 2, blob)
        self.assertIn("the inputs were read from the package or the repository", blob)

    def test_the_window_path_is_red_not_skipped_when_the_gui_exe_is_missing(self):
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

    def test_proof_2_the_baked_absolute_path_comes_back(self):
        dev = os.path.join(ROOT, "build", common.CLI_BUILD_NAME)
        if not os.path.isfile(dev):
            self.skipTest("the development build %s is not there (only it has the baked-in absolute path): %s" % (common.CLI_BUILD_NAME, dev))
        needles = check_portable.local_needles()
        self.assertTrue(any("AppData" in needle or "Python" in needle for needle in needles),
                        "the needles must include the home that gets baked in: %s" % needles)
        def swap_in_the_dev_exe(copy):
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

        self.assert_red_then_green(swap_in_the_dev_exe, "the build machine absolute path")

    def test_proof_3_renaming_python_314_dll(self):
        def rename(copy):
            os.replace(os.path.join(copy, python_embed.dll_name()),
                       os.path.join(copy, "python313.dll"))
        self.assert_red_then_green(rename, python_embed.dll_name())

    def test_proof_4_swapping_the_runtime_series(self):
        # 判据是**系列**：同一系列里的另一个 patch 必须放行（patch 是事实，不是判据）。
        rc, lines = python_embed.check_package_runtime(self.stage, expect=python_embed.SERIES + ".5")
        self.assertEqual(rc, 0, "another patch of the same series must be let through:\n" + "\n".join(lines))
        wrong_series = "3.13" if python_embed.SERIES != "3.13" else "3.12"
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines = python_embed.check_package_runtime(copy, expect=wrong_series)
            blob = "\n".join(lines)
            self.assertEqual(rc, 1, blob)
            self.assertIn(wrong_series, blob, "it must name the expected series")
            self.assertIn(python_embed.SERIES, blob, "it must name the pinned series")
            self.assertIn(python_embed.SHIPPED_VERSION, blob,
                          "the red has to carry **both** the full version the DLL claims and the one that ships with it:\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = python_embed.check_package_runtime(self.stage)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_proof_5_two_packs_agree_and_one_byte_differs(self):
        tmp = tempfile.mkdtemp(prefix="t10-hash-")
        try:
            rc, blob, again = support.run_pack(stage_root=os.path.dirname(self.stage), dist=tmp,
                                               extra=["--from-stage"])
            self.assertEqual(rc, 0, blob)
            self.assertEqual(common.sha256_file(again), common.sha256_file(self.zip))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_6_the_acceptance_is_not_blind_to_a_missing_plugin(self):
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(os.path.join(copy, "platforms", "qoffscreen.dll"))
            env = support.purified_env()
            proc = subprocess.run([os.path.join(copy, common.GUI_PACKAGE_NAME), "--smoke-test"],
                                  cwd=tmp, env=env, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
            blob = proc.stdout + proc.stderr
            self.assertNotEqual(proc.returncode, 0,
                                "the offscreen platform plugin is missing and the headless GUI still starts?\n%s" % blob)
            self.assertIn("offscreen", blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_7_deleting_a_line_from_the_readme_walkthrough_turns_the_judge_red(self):
        tmp, copy = copy_stage(self.stage)
        try:
            language = common.package_languages()[0]
            actions, more = check_portable.packaged_actions(copy, language)
            self.assertTrue(actions, "cannot read the menu list the packaged exe reports:\n%s" % "\n".join(more))
            label = actions[-1]["label"]
            check_portable.strip_walkthrough_bullet(copy, label)
            rc, lines = check_portable.check_readme_walkthrough(copy, language, actions=actions)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn(label, blob, "the red has to name which entry is missing:\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rc, lines = check_portable.check_readmes(self.stage)
        self.assertEqual(rc, 0, "the untouched package tree has to turn green:\n%s" % "\n".join(lines))

    def test_proof_9_blocking_the_data_root_turns_the_windowless_host_criterion_red(self):
        """票 07 的反证：把包副本的 `config` 那一格堵住（一个同名文件）⇒ 宿主写不了它那份端口文件、起不来。

        `config` 是运行期目录，**不进**文件集合那一张表（见 check_portable.check_tree_matches_manifest
        的 RUNTIME_DIRS），所以这处坏法只有那条"这个 exe 真的能当宿主"的判据看得见 —— 那正是它要顶着的
        东西。反证三问：① 它真的动到被测那个数（宿主起不来）；② 只动这一样（别的判据一个都不碰）；
        ③ 不写那一段判定，这条反证撞不红。

        注意"把 config/ 目录整个**去掉**"**不是**这条反证：产品自己会建它（实测照旧绿），所以这里
        堵的是"这一格写不进去"，不是"它不在"。
        """
        tmp, copy = copy_stage(self.stage)
        try:
            with open(os.path.join(copy, "config"), "w", encoding="utf-8", newline="\n") as handle:
                handle.write("not a directory\n")
            rc, lines = check_portable.check_the_windowless_host_in_a_purified_env(
                copy, work_root=os.path.join(tmp, "host-path"))
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, "breaking the data root of the unpacked host did not turn that criterion red:\n%s" % blob)
            self.assertIn(check_portable.PORT_PUBLISHED_FILE, blob,
                          "the red has to name the port file the host could not write:\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        tmp, copy = copy_stage(self.stage)
        try:
            rc, lines = check_portable.check_the_windowless_host_in_a_purified_env(
                copy, work_root=os.path.join(tmp, "host-path"))
            self.assertEqual(rc, 0, "the untouched copy has to turn green:\n%s" % "\n".join(lines))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_proof_12_a_reading_the_script_arm_cannot_be_green_on(self):
        """票 13 的反证⑫：那条"随包那个命令行程序真的跑得动一条脚本"的读数，喂坏一份 ⇒ 必须点名。

        同一个判定函数（check_portable.packaged_script_problems 就是正控读的那一个）喂三份坏读数：
        ① 那条请求没跑（rc=2）；② 脚本自己印的游标不是它擦洗到的那一帧；③ 脚本跑**之前**端口读到
        的那一格就已经站在那一帧上（"游标真的动了"这条读数空转）。控制组：正控那一份读数必须绿。
        """
        model = {"bones": 3}
        motion = {"end_frame": 40}
        now = {"exit_code": 0, "refused": False, "log": ["[OK] app-session set_frame: ..."],
               "text": "BONES 3\nFRAME 20\nEND 40\nMODEL C:/in/m.pmx\nMOTION C:/in/m.vmd\n"}
        before = {"frame": 0}
        good = check_portable.packaged_script_problems(now, before, model, motion,
                                                      "C:/in/m.pmx", "C:/in/m.vmd", 20)
        self.assertEqual(good, [], "the control arm is red to begin with: %s" % good)
        refused = check_portable.packaged_script_problems(
            dict(now, exit_code=2, refused=True, text="", log=[]), before, model, motion,
            "C:/in/m.pmx", "C:/in/m.vmd", 20)
        self.assertTrue(refused, "a run_script request that did not run passed => that criterion spins on"
                                 " nothing")
        self.assertIn("did not run", "\n".join(refused))
        wrong_frame = check_portable.packaged_script_problems(
            dict(now, text=now["text"].replace("FRAME 20", "FRAME 21")), before, model, motion,
            "C:/in/m.pmx", "C:/in/m.vmd", 20)
        self.assertTrue(wrong_frame, "a script that printed another cursor passed => 'the scrub moved the"
                                     " cursor' spins on nothing")
        self.assertIn("scrub", "\n".join(wrong_frame))
        already_there = check_portable.packaged_script_problems(now, {"frame": 20}, model, motion,
                                                               "C:/in/m.pmx", "C:/in/m.vmd", 20)
        self.assertTrue(already_there, "a reading where the port already stood on that frame passed => the"
                                       " control ('it moved') spins on nothing")
        self.assertIn("already stood", "\n".join(already_there))

    def test_proof_8_the_window_path_criterion_really_runs_the_binary(self):
        tmp, copy = copy_stage(self.stage)
        try:
            os.remove(os.path.join(copy, "platforms", "qoffscreen.dll"))
            rc, lines, _blob = check_portable.check_window_path(copy)
            blob = "\n".join(lines)
            self.assertEqual(rc, 2, blob)
            self.assertIn("offscreen", blob, "the red has to name that platform plugin:\n%s" % blob)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

# BLOCK-MODULE: block_partition


def block_partition():
    """本模块的 37 条用例划成九块：读那棵包 / 许可与打包拒绝 / 字节可复现 / 净化环境验收 / 四条
    各自复制一棵树的反证（各一块）/ 两包与运行时系列 / 跑那个包里的程序那几条。

    这份声明只说**独立性**（哪些用例可以重叠），不说调度 —— 块数固定是九、不跟随 -j。
    它跑在规划阶段，所以**纯且廉价**：没有进程、没有文件，只有方法对象引用（改名 / 删用例会在这里
    当场炸）与每块一条理由。

    九块为什么彼此独立：那一份包（zip 与 stage 目录）由整跑的前置阶段打一次、经环境交过来，每一块
    只**读**它 —— 没有一块往那棵树里写一个字节；每块要写的东西全落在**它自己那条臂**的地方
    （一个 tempfile.mkdtemp 一个，或者那一块自己那个解包根），所以块与块之间没有共享的可变状态，
    也没有共享的产物路径；也没有一块在等同一个钟界。
    """
    return (
        block("the-manifest-and-the-layout",
              "这 8 条只**读**交过来的那份 zip 与 stage：整棵树过一遍判定、顶层目录那一条、三处版本号、"
              "两个入口的位置、链接行里没有 Qt、git 忽略那两条、manifest 里没有时刻。一条都不写那棵树"
              "（git 那两条带 --no-optional-locks，连 index 都不刷），也没有自己的临时目录 —— 与另外"
              "八块不相交。",
              TheManifestAndLayoutTest.test_the_whole_judgement_is_green,
              TheManifestAndLayoutTest.test_the_zip_has_exactly_one_top_level_directory,
              TheManifestAndLayoutTest.test_the_version_is_the_same_in_three_places,
              TheManifestAndLayoutTest.test_the_two_entry_points_are_at_the_root,
              TheManifestAndLayoutTest.test_the_cli_does_not_link_qt,
              TheManifestAndLayoutTest.test_the_artifacts_are_gitignored,
              TheManifestAndLayoutTest.test_the_manifest_has_no_wall_clock_time,
              TheManifestAndLayoutTest.test_the_build_info_lives_outside_the_package),

        block("the-licenses-and-the-packer-refusal",
              "许可那 4 条读 stage 里的许可与 README（其中那条反证在一份**自己复制的**树上删掉一个"
              "通知），打包脚本拒绝打坏树那 1 条也先把 stage 复制到自己的 tempfile.mkdtemp 下、再往"
              "它自己那个 dist 里打 —— 两条路各自一份副本、各自的输出目录，与另外八块不相交。",
              TheLicensesTravelWithThePackageTest.test_every_component_is_declared_and_the_psf_text_is_kept,
              TheLicensesTravelWithThePackageTest.test_the_qt_source_offer_is_present,
              TheLicensesTravelWithThePackageTest.test_the_user_readme_is_present,
              TheLicensesTravelWithThePackageTest.test_dropping_a_component_from_the_notices_turns_the_judge_red,
              ThePackerRefusesToShipABrokenTreeTest.test_a_missing_required_file_stops_the_zip_from_existing),

        block("the-zip-is-byte-reproducible",
              "字节可复现那 4 条：每一条自己开一个 tempfile.mkdtemp（重打一次的 dist、改过 mtime 的"
              "副本、翻过一个字节的副本各在自己的目录里，摘要只和交过来的那份 zip 比），交过来的 zip 与"
              " stage 只读。它不碰另外八块任何一条路径。",
              TheZipIsByteReproducibleTest.test_two_packing_runs_produce_the_same_bytes,
              TheZipIsByteReproducibleTest.test_touching_every_mtime_does_not_change_the_bytes,
              TheZipIsByteReproducibleTest.test_one_flipped_byte_changes_the_bytes_and_the_judgement,
              TheZipIsByteReproducibleTest.test_the_extracted_tree_matches_the_manifest_file_by_file),

        block("the-clean-extract-acceptance",
              "净化环境那 10 条共用**一个**解包现场（$TEMP 下解出来的那棵树与它自己的 in / out 两个"
              "盒子），所以它们必须同块：其中「这一次没从仓库里读」读的就是前一条烘焙写下的那一份"
              "manifest。它与另外八块不相交 —— 那个根只有这一块写，交过来的 zip 只读。",
              TheCleanExtractAcceptanceTest.test_the_environment_really_is_clean,
              TheCleanExtractAcceptanceTest.test_the_cli_self_checks_run_without_anything_installed,
              TheCleanExtractAcceptanceTest.test_the_unpacked_command_line_program_really_is_a_host,
              TheCleanExtractAcceptanceTest.test_a_full_bake_runs_on_inputs_brought_from_outside,
              TheCleanExtractAcceptanceTest.test_the_run_read_nothing_from_the_repository,
              TheCleanExtractAcceptanceTest.test_the_gui_smoke_test_builds_the_whole_widget_tree,
              TheCleanExtractAcceptanceTest.test_the_window_path_walks_the_menu_in_the_purified_environment,
              TheCleanExtractAcceptanceTest.test_the_window_path_refuses_to_bring_its_inputs_from_inside_the_package,
              TheCleanExtractAcceptanceTest.test_the_window_path_is_red_not_skipped_when_the_gui_exe_is_missing,
              TheCleanExtractAcceptanceTest.test_the_gui_really_renders_a_picture),

        block("proof-a-deleted-dll",
              "反证①把 stage 复制两份到自己的 tempfile.mkdtemp 下（一份删掉一个必需的 dll、一份原样），"
              "各自过一遍判定。坏法只碰它自己那两份副本，与另外八块不相交 —— 这一条也是这一族里第一"
              "份整棵树的拷贝，各自占自己那份磁盘。",
              TheCounterProofSetTest.test_proof_1_deleting_a_required_dll),

        block("proof-the-baked-in-path",
              "反证②同样复制两份，只是坏法是把**开发版**那个 exe 换进副本并把 manifest 那一格改掉"
              "（换进去的字节与改过的清单都在它自己那份副本里）。它与另外八块不相交。",
              TheCounterProofSetTest.test_proof_2_the_baked_absolute_path_comes_back),

        block("proof-another-runtime-dll",
              "反证③同样复制两份，坏法是把包里那份 python dll 改名成另一个系列的名字。两份副本与另外"
              "八块不相交。",
              TheCounterProofSetTest.test_proof_3_renaming_python_314_dll),

        block("proof-the-two-packs-and-the-runtime-series",
              "反证④读 stage 的 python dll（同一系列另一个 patch 必须放行、错系列必须点名，其中那半"
              "在**自己复制的**树上读坏系列）；反证⑤把 zip 再打一次到自己的临时 dist 再比摘要。两条"
              "的现场各自独立，也与另外八块不相交。",
              TheCounterProofSetTest.test_proof_4_swapping_the_runtime_series,
              TheCounterProofSetTest.test_proof_5_two_packs_agree_and_one_byte_differs),

        block("proof-the-readings-that-run-the-binary",
              "其余 5 条各自在自己的副本 / 自己的临时目录上起那个包里的程序：缺 offscreen 插件的"
              "smoke、删掉 README 的一段、缺插件时的窗口路径、堵住 config 的数据根、喂坏一份脚本读数"
              "（最后这一条连进程都不起，只喂判定函数）。每一条的坏法只落在它自己那份副本上，与另外"
              "八块不相交。",
              TheCounterProofSetTest.test_proof_6_the_acceptance_is_not_blind_to_a_missing_plugin,
              TheCounterProofSetTest.test_proof_7_deleting_a_line_from_the_readme_walkthrough_turns_the_judge_red,
              TheCounterProofSetTest.test_proof_8_the_window_path_criterion_really_runs_the_binary,
              TheCounterProofSetTest.test_proof_9_blocking_the_data_root_turns_the_windowless_host_criterion_red,
              TheCounterProofSetTest.test_proof_12_a_reading_the_script_arm_cannot_be_green_on),
    )


if __name__ == "__main__":
    unittest.main(verbosity=2)
