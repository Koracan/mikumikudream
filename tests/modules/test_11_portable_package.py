#!/usr/bin/env python3
# WINDOW-MODULE: every arm starts a copy of the packaged window program, need windows cold start budget.
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import zlib

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from tools.portable import portable_common as common   # noqa: E402
from tools.runtime import deploy_qt                 # noqa: E402
import portable_host_support as host_support        # noqa: E402
import portable_stub_support as stub_support        # noqa: E402
import portable_support as support                  # noqa: E402
import portable_window_support as window_support    # noqa: E402
from gui_shell_support import machine_has_a_display    # noqa: E402
from window_face_support import prelude as face_prelude   # noqa: E402

FIXTURE_MODEL = window_support.WINDOW_PATH_MODEL
FIXTURE_MOTION = window_support.WINDOW_PATH_MOTION
FIXTURES = os.path.join(ROOT, "assets", "fixtures")


def package_parts(testcase):
    return support.package_once(testcase)


class ThePackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive, cls.package, _blob = package_parts(cls)

    def test_the_archive_has_exactly_one_top_level_directory(self):
        names = common.archive_names(self.archive)
        self.assertTrue(names, "an empty archive")
        tops = {name.split("/", 1)[0] for name in names}
        self.assertEqual(len(tops), 1, "the archive must have exactly one top level directory: %r" % sorted(tops))
        expected = support.package_name(common.project_version())
        self.assertEqual(tops.pop(), expected)
        self.assertEqual(os.path.basename(self.package), expected)

    def test_the_programs_and_the_double_click_entry_are_at_the_root(self):
        for name in (common.GUI_PACKAGE_NAME, common.CLI_PACKAGE_NAME):
            self.assertTrue(os.path.isfile(os.path.join(self.package, name)), name)
        if common.LAUNCHER_PACKAGE_NAME:
            self.assertTrue(os.path.isfile(os.path.join(self.package, common.LAUNCHER_PACKAGE_NAME)),
                            "the file a user double-clicks has to sit next to the window it starts")
        self.assertEqual(dict(common.EXE_MAP)[common.DOUBLE_CLICK_BUILD_NAME], common.DOUBLE_CLICK_PACKAGE_NAME,
                         "the build name of the double-click entry to its name inside the package has to be one single mapping (do not assemble it again somewhere else)")

    def test_the_cli_does_not_link_qt(self):
        qt_root = support.require_qt(self)
        rc, lines = deploy_qt.cli_is_qt_free(os.path.join(self.package, common.CLI_PACKAGE_NAME),
                                            qt_root)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_artifacts_are_gitignored(self):
        proc = subprocess.run(["git", "check-ignore", "-v", self.archive], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0,
                         "the packaged products must be covered by .gitignore (not covered means they can be committed by accident): %s"
                         % (proc.stdout + proc.stderr))
        status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                                text=True, encoding="utf-8", errors="replace")
        self.assertNotIn("build/dist", (status.stdout or "").replace("\\", "/"),
                         "the packaged products must not show up in git status")


class TheLicensesTravelWithThePackageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive, cls.package, _blob = package_parts(cls)

    def test_every_component_is_declared_and_the_psf_text_is_kept(self):
        rc, lines = support.check_licenses(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))
        packaged = os.path.join(self.package, "python", "LICENSE.txt")
        copy = os.path.join(self.package, "licenses", "Python-PSF-LICENSE.txt")
        self.assertTrue(os.path.isfile(packaged), "PSF-2.0 requires keeping the LICENSE.txt that ships with the runtime")
        self.assertEqual(common.sha256_file(packaged), common.sha256_file(copy),
                         "the one in licenses/ must be the very same file (not a second copy)")


class ThePackagedRuntimeAcceptanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive, cls.package, _blob = package_parts(cls)

    def test_the_packaged_bindings_import_from_inside_the_package(self):
        rc, lines = window_support.check_the_bindings(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_packaged_stub_interpreter_is_isolated(self):
        rc, lines = stub_support.check_the_stub_interpreter(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_packaged_ops_stub_matches_the_program(self):
        rc, lines = stub_support.check_ops_stub(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))
        rc, lines = stub_support.check_py_typed(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_control_port_answers_in_the_sanitized_environment(self):
        rc, lines = host_support.check_control_port_in_purified_env(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_control_port_preference_off_is_refused(self):
        rc, lines = host_support.check_control_port_preference_off(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))

    def test_the_window_path_runs_in_the_sanitized_environment(self):
        rc, lines, _blob = window_support.check_window_path(self.package)
        self.assertEqual(rc, 0, "\n".join(lines))


class TheCleanExtractAcceptanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive, cls.pkg, _blob = package_parts(cls)
        cls.clean = os.path.dirname(cls.pkg)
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
                         "the acceptance must run outside the repository: %s" % self.clean)

    @staticmethod
    def data_root(blob):
        for line in blob.splitlines():
            if line.startswith("[INFO] data root:"):
                return line.split(":", 1)[1].strip()
        return None

    def test_the_unpacked_command_line_program_really_is_a_host(self):
        rc, lines = host_support.check_the_windowless_host_in_a_purified_env(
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
