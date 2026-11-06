#!/usr/bin/env python3
"""这一版命令行只剩自己的手势：看文档、看版本、在一段临时会话里跑一段脚本、问数据目录与 python 运行时、
起停后台宿主。算子不再能从命令行按名字跑到。

判据都落在外面：退出码、stdout / stderr 上的句子、盘上的字节与端口文件、脚本自己交回的结论。算子名单来自
产品自己的机读出口，判据不打开 src/ 下任何文本。
"""
# -*- coding: utf-8 -*-
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t11-cli-gestures")
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")

SESSION_LINE = re.compile(r"^\[SESSION\] (?P<verb>[a-z]+) (?P<fields>.*)$")
PORT_FILE_NAME = "control-port.json"
AN_OPERATOR = "select_model"
NO_SUCH_NAME = "bake"
OLD_SPELLINGS = (("-b", "--python"), ("--batch", "--python"), ("--python",))


def environment(**overrides):
    env = dict(os.environ)
    for name in ("MMDM_DATA_DIR", "MMDM_DATA_MODE", "MMDM_SESSION_HOST_PUBLISH",
                 "MMDM_SESSION_HOST_CLAIM_HOLD", "QT_QPA_PLATFORM", "MMDM_UI_LANG"):
        env.pop(name, None)
    for name, value in overrides.items():
        env[name] = value
    return env


def run_mmdm(*argv, env=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=environment() if env is None else env)


def text_of(proc):
    return (proc.stdout or "") + (proc.stderr or "")


def fold(text, limit=900):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def write_script(name, body):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    return path


def operators_on_the_page(page, names):
    return sorted(name for name in names if re.search(r"^\s+" + re.escape(name) + r"\b", page, re.M))


def operator_names():
    proc = run_mmdm("--api-json")
    if proc.returncode != 0:
        raise AssertionError("mmdm --api-json is not green (rc=%d): %s" % (proc.returncode, fold(text_of(proc))))
    return sorted(str(row.get("name", "")) for row in json.loads(proc.stdout)["operators"])


class TheHelpPageListsOnlyTheGesturesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.help = run_mmdm("--help")
        cls.names = operator_names()

    def test_not_one_operator_name_appears_on_the_page(self):
        self.assertEqual(self.help.returncode, 0, fold(text_of(self.help)))
        listed = operators_on_the_page(self.help.stdout, self.names)
        self.assertEqual(listed, [],
                         "the help page lists these operators: %s -- this version's command line has only its own"
                         " gestures (%s)" % (listed, fold(self.help.stdout)))

    def test_a_page_that_lists_an_operator_is_named(self):
        self.assertIn(AN_OPERATOR, self.names, "this reading needs the operator it doctors the page with")
        doctored = self.help.stdout + "operators:\n  " + AN_OPERATOR + "\n     an operator somebody left behind\n"
        self.assertEqual(operators_on_the_page(doctored, self.names), [AN_OPERATOR],
                         "a page that lists an operator is judged as fine => this criterion reads nothing")

    def test_the_four_gestures_of_this_version_are_on_the_page(self):
        page = self.help.stdout
        for gesture in ("--version", "--help", "python <script.py>", "--python-info", "--data-dir",
                        "--session start", "--session stop"):
            self.assertIn(gesture, page, "the help page does not carry %r: %s" % (gesture, fold(page)))

    def test_the_page_does_not_answer_for_one_operator(self):
        asked = run_mmdm("--help", AN_OPERATOR)
        self.assertEqual(asked.returncode, 2, "asking for one operator's page has to be refused: %s"
                         % fold(text_of(asked)))
        self.assertEqual(asked.stdout, "", "the refusal printed half a page: %s" % asked.stdout)


class TheVersionLineIsNotAnOperatorsTest(unittest.TestCase):

    def test_the_version_is_printed_and_no_operator_of_that_name_exists(self):
        self.assertNotIn("version", operator_names(),
                         "the registry still carries a 'version' operator: the version line has to be the"
                         " command line's own gesture and not an operator's answer")
        proc = run_mmdm("--version")
        self.assertEqual(proc.returncode, 0, fold(text_of(proc)))
        self.assertIn("MikuMikuDream ", proc.stdout, "the version line does not name the tool: %s"
                      % fold(proc.stdout))
        self.assertIn("Bullet ", proc.stdout, "the version line does not name the physics engine: %s"
                      % fold(proc.stdout))


class OneNameFourAnswersTest(unittest.TestCase):
    """同一个拼法在这个版本里只有这几种答复之一：这不是命令（2）、这是算子（3）、它跑了（0/脚本的码）。"""

    def test_an_operator_name_is_not_a_command(self):
        proc = run_mmdm(AN_OPERATOR)
        self.assertEqual(proc.returncode, 3,
                         "naming an operator has to be 'this name is an operator' (3): %s" % fold(text_of(proc)))
        said = text_of(proc)
        self.assertIn(AN_OPERATOR, said, "the answer does not name what was asked for: %s" % said)
        self.assertIn("operator", said, "the answer does not say it is an operator: %s" % said)
        self.assertIn("script", said, "the answer does not say to run it in a script: %s" % said)
        self.assertEqual(proc.stdout, "", "a refusal printed half an answer: %s" % proc.stdout)

    def test_a_name_that_is_neither_a_command_nor_an_operator_says_both(self):
        proc = run_mmdm(NO_SUCH_NAME)
        self.assertEqual(proc.returncode, 2,
                         "a name nobody carries has to be 'no command either' (2): %s" % fold(text_of(proc)))
        said = text_of(proc)
        self.assertIn(NO_SUCH_NAME, said, "the answer does not name what was asked for: %s" % said)
        self.assertIn("no command", said, "the answer does not say there is no such command: %s" % said)
        self.assertIn("no operator", said, "the answer does not say there is no such operator either: %s" % said)

    def test_the_old_script_spellings_are_refused_by_name(self):
        script = write_script("gone.py", "print('SHOULD NOT RUN')\n")
        for spelling in OLD_SPELLINGS:
            with self.subTest(spelling=" ".join(spelling) + " <script>"):
                proc = run_mmdm(*spelling, script)
                said = text_of(proc)
                self.assertEqual(proc.returncode, 2, "%s: the old spelling is a named refusal (2): %s"
                                 % (" ".join(spelling), fold(said)))
                self.assertIn(spelling[-1], said, "%s: the refusal does not name the spelling it refused: %s"
                              % (" ".join(spelling), said))
                self.assertIn("mmdm python", said, "%s: the refusal does not name the way that replaced it: %s"
                              % (" ".join(spelling), said))
                self.assertNotIn("SHOULD NOT RUN", proc.stdout,
                                 "%s: the retired spelling still ran the script" % (" ".join(spelling),))


END_TO_END = """import os, sys
import mmdm

here = os.path.dirname(os.path.abspath(__file__))
project = os.path.join(here, "project.json")
product = os.path.join(here, "baked.vmd")
for path in (project, product):
    if os.path.isfile(path):
        os.remove(path)

print("ARGV " + repr(sys.argv[1:]))
mmdm.invoke_operator("new_project")
mmdm.invoke_operator("add_model", path=__MODEL__)
mmdm.invoke_operator("save_project", path=project)
mmdm.invoke_operator("open_project", path=project)
mmdm.invoke_operator("select_row", row="bone:2")
mmdm.invoke_operator("edit_pose", component="px", value=0.25)
digest = mmdm.invoke_operator("digest", scope="edit_data", frame="None", start_frame="None",
                              preview="None")["data"]
mmdm.invoke_operator("export_baked_vmd", path=product)
while not mmdm.invoke_operator("export_progress")["data"].get("finished"):
    pass
print("DIGEST " + digest["digest_value"])
print("PRODUCT %d" % os.path.getsize(product))
print("SURFACE " + digest["surface"])
"""


class AScriptRunsInATemporarySessionTest(unittest.TestCase):

    def test_the_four_steps_of_an_edit_and_a_delivery_run_and_the_arguments_arrive_as_they_are(self):
        script = write_script("end_to_end.py", END_TO_END.replace("__MODEL__", repr(MODEL)))
        proc = run_mmdm("python", script, "--", "one", "two three", "--not-a-flag")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, "the script has to end at its own conclusion (0): %s" % fold(blob))
        self.assertIn("ARGV ['one', 'two three', '--not-a-flag']", proc.stdout,
                      "the arguments were not handed over as they are: %s" % fold(proc.stdout))
        found = re.search(r"^DIGEST ([0-9a-f]{64})$", proc.stdout, re.M)
        self.assertIsNotNone(found, "the edit-data digest was not computed: %s" % fold(blob))
        product = re.search(r"^PRODUCT (\d+)$", proc.stdout, re.M)
        self.assertIsNotNone(product, "the baked VMD was not written: %s" % fold(blob))
        self.assertGreater(int(product.group(1)), 0, "the baked VMD is empty")
        self.assertIn("SURFACE script", proc.stdout,
                      "the session this script ran on does not report itself as the script's own front end: %s"
                      % fold(proc.stdout))

    def test_the_script_decides_the_exit_code(self):
        crashed = write_script("crashes.py", "raise ValueError('boom')\n")
        proc = run_mmdm("python", crashed)
        self.assertEqual(proc.returncode, 1, "a script that crashed on its own is 1: %s" % fold(text_of(proc)))
        chosen = write_script("chooses.py", "import sys\nsys.exit(3)\n")
        proc = run_mmdm("python", chosen)
        self.assertEqual(proc.returncode, 3, "the script's own exit code has to be this one: %s"
                         % fold(text_of(proc)))
        fine = write_script("fine.py", "import mmdm\nprint(sorted(mmdm.invoke_operator('state')['data'])[:0] == [])\n")
        proc = run_mmdm("python", fine)
        self.assertEqual(proc.returncode, 0, "a script that ran is 0: %s" % fold(text_of(proc)))

    def test_the_module_has_no_entry_that_runs_without_a_session(self):
        script = write_script("no_second_way.py",
                              "import mmdm\nprint('HAS_EXECUTE', hasattr(mmdm, 'execute_operator'))\n")
        proc = run_mmdm("python", script)
        self.assertEqual(proc.returncode, 0, fold(text_of(proc)))
        self.assertIn("HAS_EXECUTE False", proc.stdout,
                      "the module still carries a second entry: %s" % fold(proc.stdout))

    def test_the_arguments_of_the_gesture_itself_are_refused_by_name(self):
        script = write_script("plain.py", "print('RAN')\n")
        proc = run_mmdm("python", script, "stray")
        self.assertEqual(proc.returncode, 2, "an argument before '--' is refused: %s" % fold(text_of(proc)))
        self.assertIn("'--'", text_of(proc), "the refusal does not say where a script's own arguments go: %s"
                      % fold(text_of(proc)))
        self.assertNotIn("RAN", proc.stdout, "the refused call still ran the script")
        bare = run_mmdm("python")
        self.assertEqual(bare.returncode, 2, "the gesture without a script is refused: %s" % fold(text_of(bare)))


class TheTemporarySessionIsNotAHostTest(unittest.TestCase):

    def test_a_background_host_and_a_script_do_not_lock_each_other(self):
        data = os.path.join(TMP, "data-root")
        shutil.rmtree(data, ignore_errors=True)
        os.makedirs(data)
        env = environment(MMDM_DATA_DIR=data)
        port_file = os.path.join(data, "config", PORT_FILE_NAME)
        started = run_mmdm("--session", "start", "--port", "0", env=env)
        self.assertEqual(started.returncode, 0, "the background host did not start: %s" % fold(text_of(started)))
        lines = [line for line in started.stdout.splitlines() if SESSION_LINE.match(line.strip())]
        self.assertTrue(lines, "the host printed no start line: %s" % fold(started.stdout))
        fields = dict(piece.partition("=")[::2] for piece in SESSION_LINE.match(lines[0].strip()).group("fields").split())
        try:
            self.assertTrue(os.path.isfile(port_file), "the host published no port file: %s" % port_file)
            with open(port_file, "rb") as handle:
                published = handle.read()
            self.assertIn(str(fields.get("pid", "")), published.decode("utf-8"),
                          "the port file does not carry the pid the host printed: %r" % published)
            script = write_script("beside_a_host.py",
                                  "import mmdm\nprint('SCRIPT_OK', mmdm.invoke_operator('state')['data']['surface'])\n")
            proc = run_mmdm("python", script, env=env)
            self.assertEqual(proc.returncode, 0,
                             "the script could not run while a host holds this data root: %s" % fold(text_of(proc)))
            self.assertIn("SCRIPT_OK script", proc.stdout, fold(proc.stdout))
            with open(port_file, "rb") as handle:
                again = handle.read()
            self.assertEqual(published, again,
                             "the script moved the port file of the host that was already there: %r -> %r"
                             % (published, again))
            listing = sorted(os.listdir(data))
            self.assertEqual(listing, ["cache", "config", "projects"],
                             "the script left something else on this data root: %s" % listing)
        finally:
            stopped = run_mmdm("--session", "stop", env=env)
            self.assertEqual(stopped.returncode, 0, "the host did not stop: %s" % fold(text_of(stopped)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
