#!/usr/bin/env python3
"""工程 case 在入口与记账两处的形状：混着给的参数被点名拒绝，工程规格把工程记成唯一输入。"""
# SELF-TEST-MODULE: tools/mmd_harness -- the project case of the harness, judged on its argument gate and on the input record it hands to the run and to the collector
import io
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TESTS)
TOOLS = os.path.join(ROOT, "tools")
for _path in (TESTS, ROOT):
    if _path not in sys.path:
        sys.path.insert(0, _path)

if os.name != "nt":
    raise unittest.SkipTest("the harness drives a real MikuMikuDance window: its win32 layer loads user32 and"
                            " kernel32, which only exist on Windows")

from tools.common import hashing  # noqa: E402
import tmp_root  # noqa: E402
from tools.mmd_harness import __main__ as cli  # noqa: E402
from tools.mmd_harness import install as harness_install  # noqa: E402
from tools.mmd_harness import runner  # noqa: E402

TMP = tmp_root.tmp_dir("t123")
#: 一个用不了的安装：被拒的那几臂连解析都到不了它。
UNUSABLE_INSTALL = os.path.join(TMP, "no-such-mmd")
PMX = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.pmx")
VMD = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.vmd")
SETTINGS_INI = ("[Settings]\r\nScriptName=\r\nStartFrame=0\r\nEndFrame=30\r\n"
                "ScriptCallSetting=0\r\nExportFPS=30\r\n")


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def run_cli(argv):
    buffer = io.StringIO()
    saved = sys.stdout
    sys.stdout = buffer
    try:
        rc = cli.main(argv)
    finally:
        sys.stdout = saved
    return rc, buffer.getvalue()


def case_args(out, *extra):
    return ["run", "--install", UNUSABLE_INSTALL, "--case", "pmm", "--out", out] + list(extra)


def fake_install(base):
    root = os.path.join(base, "mmd")
    write(os.path.join(root, "d3d9.dll"), b"a fake bridge\n")
    write(os.path.join(root, "MikuMikuDance_CHS.exe"), b"a fake exe\n")
    os.makedirs(os.path.join(root, "mmdbridge_scripts"), exist_ok=True)
    write(os.path.join(root, "mmdbridge_settings", "MikuMikuDance_CHS.exe.ini"),
          bytes([0xFF, 0xFE]) + SETTINGS_INI.encode("utf-16-le"))
    return harness_install.MmdInstall(root)


class AMixedCaseIsRefusedTest(unittest.TestCase):

    def test_a_project_beside_a_model_pair_or_a_generated_fixture_is_refused_by_name(self):
        arms = (
            ("the model pair", ["--project", PMX, "--model", PMX, "--motion", VMD]),
            ("--generate-fixture", ["--project", PMX, "--generate-fixture"]),
        )
        for label, extra in arms:
            out = os.path.join(TMP, "mixed", label.strip("- ").replace(" ", "-"))
            rc, text = run_cli(case_args(out, *extra))
            self.assertEqual(rc, cli.EXIT_FAIL, "%s: rc=%d, output=%r" % (label, rc, text))
            self.assertIn("--project", text, label)
            self.assertIn("cannot come with", text, label)
            self.assertFalse(os.path.exists(os.path.join(out, "run.json")),
                             "%s: a refused case must not leave a run behind" % label)
            self.assertFalse(os.path.isdir(out),
                             "%s: a refused case must not even make its output directory" % label)

    def test_a_project_alone_passes_the_argument_gate(self):
        out = os.path.join(TMP, "alone")
        rc, text = run_cli(case_args(out, "--project", PMX))
        self.assertEqual(rc, cli.EXIT_INSTALL, "output=%r" % text)
        self.assertIn(UNUSABLE_INSTALL, text)
        self.assertNotIn("--model", text)
        self.assertFalse(os.path.exists(os.path.join(out, "run.json")))


class TheInputsOfASpecTest(unittest.TestCase):

    def test_a_project_spec_records_the_project_and_its_hash(self):
        project = write(os.path.join(TMP, "records", "miku-lamb.pmm"),
                        b"Polygon Movie maker 0002\n")
        spec = runner.CaseSpec(case="pmm", model=None, motion=None,
                               out_dir=os.path.join(TMP, "records", "out"), project=project)
        self.assertIsNone(spec.model)
        self.assertIsNone(spec.motion)
        self.assertEqual(spec.project, os.path.abspath(project))
        self.assertEqual(runner.inputs_of(spec),
                         {"project": {"path": os.path.abspath(project),
                                      "sha256": hashing.sha256_file(project)}})

    def test_a_model_spec_records_the_model_and_the_motion(self):
        spec = runner.CaseSpec(case="dense", model=PMX, motion=VMD,
                               out_dir=os.path.join(TMP, "records", "out"))
        self.assertIsNone(spec.project)
        self.assertEqual(runner.inputs_of(spec),
                         {"model": {"path": os.path.abspath(PMX),
                                    "sha256": hashing.sha256_file(PMX)},
                          "motion": {"path": os.path.abspath(VMD),
                                     "sha256": hashing.sha256_file(VMD)}})


class TheDeployOfAProjectCaseTest(unittest.TestCase):

    def test_the_collector_config_names_the_project_in_both_input_cells(self):
        base = os.path.join(TMP, "deploy")
        project = write(os.path.join(base, "miku-lamb.pmm"), b"Polygon Movie maker 0002\n")
        install = fake_install(base)
        spec = runner.CaseSpec(case="pmm", model=None, motion=None,
                               out_dir=os.path.join(base, "out"), install=install.root,
                               project=project)
        rec = {}
        dep = runner.deploy(spec, install, lambda message: None, rec)
        try:
            config = rec["collector"]["config"]
            self.assertEqual(config["model_path"], os.path.abspath(project))
            self.assertEqual(config["motion_path"], os.path.abspath(project))
        finally:
            dep.restore()
        self.assertEqual(dep.verify(), [], "the deployment must leave the install byte for byte")


if __name__ == "__main__":
    unittest.main()
