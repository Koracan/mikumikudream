#!/usr/bin/env python3
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/window_ledger.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
"""帮助页与它的两份副本。

票 09 削过：原来 44 条判九件事，其中六件不是产品事实或不是这一件事的唯一来源——
帮助页的行宽上限（200 字节）、节与节之间不许粘行、页里不许出现票号/ADR 号/仓内路径/内部符号/§ 指针
（前两族判的是今天这份渲染的排版，第三族把"帮助是给人看的散文"变成了关键词禁令：写一句"配置住在
profiles/ 下"就会红）；「未知 action 被拒」「两个帮助动作的菜单与命令」「每次触发写一次「上一次结果」」
「key widgets=15/15」在 test_59 已经各判一遍（同一件坏事只留一条，那些留在 test_59）；
「没有帮助动作的那一跑不印 [HELP]」是"某件事没发生"，没有对应的坏法。
今天留四件，各一条，且每条自己带反证：
一、Help → 用法 那一份载荷与 `mmdm_gui --help` 的 stdout 逐字节相同，帮助面板与状态栏里是同一份副本；
二、About 里每一项都能到达（版本 / Qt 两格 / 平台 / 四份许可证文本 / Qt 源码提供路径），
    而且它点名的那些许可证真的按打包配方进得了包；
三、无头（offscreen）时那两个帮助命令走的是 log-only：一个面板都不许亮，理由里点名无头这个成因；
四、`--help` 多给一个参数是拒绝（rc=2、点名那个多余的东西、stdout 为空），而 `--help <已声明的入口>`
    照旧渲染那个入口的页。
要重新立排版那一半（行宽 / 粘行 / 关键词禁令）：先把这份帮助页变成产品自报的读数里的一格（例如
每节的行数与哈希），判据读那一格而不是自己切行。
票 12 削过：回头找那一处漂移的反证不再钉判据自己写的那句 "not the same copy"——判别式本身已经点了行号与两侧的值，
判词怎么写不是产品面。重新立：那句话进产品读数。
"""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

import hashing  # noqa: E402
from test_59_window_wiring import run_raw, text_of  # noqa: E402

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t67-help-visible")
PROBE_RUNS = {}
PRODUCT_OPS = ("save_project", "export_baked_vmd", "dump_bones")


def trigger(action):
    return "mmdm.invoke_operator('trigger_action', action=%r)" % action


HELP_USAGE = trigger("mmdm_action_help_usage")
HELP_ABOUT = trigger("mmdm_action_help_about")


def write_script(lines):
    """这一跑的输入是一份脚本文件（探针只收文件，不收内联源码）。

    文件名由内容定：两条不同的脚本落在两个路径上，于是"逐字相同的命令行共用一扇窗口"这条预算纪律
    仍然只对逐字相同的输入生效。
    """
    os.makedirs(TMP, exist_ok=True)
    source = "import mmdm\n" + "".join(line + "\n" for line in lines)
    path = os.path.join(TMP, "probe-%s.py" % hashing.sha256_bytes(source.encode("utf-8"))[:16])
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(source)
    return path


def probe_process(lines, **kwargs):
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("probe_process got unexpected keyword arguments: %r" % (kwargs,))
    argv = ["python"]
    if profile is not None:
        argv += ["--profile", profile]
    argv += ["--script", write_script(lines)]
    return run_raw(*argv, env=extra)


def probe_key(kwargs):
    extra = tuple(sorted((kwargs.get("env") or {}).items()))
    inherited = tuple(sorted((name, value) for name, value in os.environ.items()
                             if name.startswith("MMDM_")))
    return (kwargs.get("profile", "none"), extra, inherited)


def remember(ops, kwargs, proc, serves_prefixes):
    if any(needle in line for line in ops for needle in PRODUCT_OPS):
        return
    PROBE_RUNS.setdefault(probe_key(kwargs), []).append((tuple(ops), proc, serves_prefixes))


def run_probe(*ops, **kwargs):
    for recorded, proc, serves_prefixes in PROBE_RUNS.get(probe_key(kwargs), ()):
        if recorded == tuple(ops) or (serves_prefixes and recorded[:len(ops)] == tuple(ops)):
            return proc
    proc = probe_process(ops, **kwargs)
    remember(ops, kwargs, proc, False)
    return proc


def warm_probe(*ops, **kwargs):
    proc = probe_process(ops, **kwargs)
    remember(ops, kwargs, proc, True)
    return proc


HELP_LINE = re.compile(
    r"^\[HELP\] window op (?P<index>\d+) kind=(?P<kind>\S+) platform=(?P<platform>\S+) "
    r"headless=(?P<headless>[01]) interactive=(?P<interactive>[01]) display=(?P<display>\S+) "
    r"reason='(?P<reason>[^']*)' display_calls=(?P<display_calls>\d+) shown=(?P<shown>\d+) "
    r"panel_found=(?P<panel_found>[01]) panel_visible=(?P<panel_visible>[01]) "
    r"payload_bytes=(?P<payload_bytes>\d+) payload_lines=(?P<payload_lines>\d+) "
    r"payload_sha256=(?P<payload_sha256>\S+) panel_text_bytes=(?P<panel_text_bytes>\d+) "
    r"panel_text_sha256=(?P<panel_text_sha256>\S+) "
    r"panel_text_matches_payload=(?P<panel_text_matches_payload>[01]) "
    r"statusbar_has_payload=(?P<statusbar_has_payload>[01]) truth_table=(?P<truth_table>\S+)$")
HELP_BEGIN = re.compile(r"^\[HELP-PAYLOAD\] window op (?P<index>\d+) kind=(?P<kind>\S+) "
                        r"begin bytes=(?P<bytes>\d+) lines=(?P<lines>\d+) sha256=(?P<sha256>\S+)$")
HELP_END = re.compile(r"^\[HELP-PAYLOAD\] window op (?P<index>\d+) kind=(?P<kind>\S+) end$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
VERSION_LINE = re.compile(r"^mmdm_gui (?P<version>\S+) \(MikuMikuDream\)$")
QT_VERSION_LINE = re.compile(r"^Qt: build (?P<build>\S+) / runtime (?P<runtime>\S+)$")
PROBE_INFO = re.compile(r"^\[INFO\] gui window probe: platform=(?P<platform>\S+) ")

HELP_DOCK = "mmdm_dock_help"
HELP_TEXT = "mmdm_help_text"
REPO_LICENSE_FILES = ("licenses/LICENSE", "licenses/THIRD_PARTY_NOTICES",
                      "licenses/Qt-LGPL-3.0.txt", "licenses/Qt-GPL-3.0.txt")
PACKER = "tools/portable_common.py"
PACKER_SOURCE_OFFER = "licenses/Qt-SOURCE-OFFER.txt"
PACKER_ENTRY = re.compile(r'\("(?P<package>licenses/[^"]+)",\s*"(?P<source>repo:[^"]+)"\)')


def sha256_text(text):
    return hashing.sha256_bytes(text.encode("utf-8"))


def flatten(text):
    return text.replace("\n", " / ")


def help_lines(proc):
    out = []
    for line in proc.stdout.split("\n"):
        match = HELP_LINE.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["index"] = int(fields["index"])
            out.append(fields)
    return out


def payload_block(proc, index, kind):
    lines = proc.stdout.split("\n")
    start = None
    for position, line in enumerate(lines):
        match = HELP_BEGIN.match(line.strip())
        if match and int(match.group("index")) == index and match.group("kind") == kind:
            start = (position, match.groupdict())
            break
    if start is None:
        raise AssertionError("the probe did not print the [HELP-PAYLOAD] begin line of op %d kind=%s:\n%s"
                             % (index, kind, text_of(proc)))
    position, fields = start
    collected = []
    for line in lines[position + 1:]:
        match = HELP_END.match(line.strip())
        if match and int(match.group("index")) == index and match.group("kind") == kind:
            return "\n".join(collected) + "\n", fields
        collected.append(line)
    raise AssertionError("the probe did not print the [HELP-PAYLOAD] end line of op %d kind=%s:\n%s"
                         % (index, kind, text_of(proc)))


def status_of(proc, index):
    for line in proc.stdout.split("\n"):
        match = STATUS_LINE.match(line)
        if match and int(match.group("index")) == index:
            fields = match.groupdict()
            fields["raw"] = line
            return fields
    raise AssertionError("the probe did not print the [STATUS] line of the op number %d:\n%s" % (index, text_of(proc)))


def version_facts():
    proc = run_raw("--version")
    blob = text_of(proc)
    version = None
    qt = None
    for line in proc.stdout.split("\n"):
        match = VERSION_LINE.match(line.strip())
        if match:
            version = match.group("version")
        match = QT_VERSION_LINE.match(line.strip())
        if match:
            qt = (match.group("build"), match.group("runtime"))
    if proc.returncode != 0 or version is None or qt is None:
        raise AssertionError("mmdm_gui --version gave no usable version / Qt facts (rc=%d):\n%s"
                             % (proc.returncode, blob))
    return version, qt[0], qt[1]


def platform_fact(proc):
    for line in proc.stdout.split("\n"):
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.group("platform")
    raise AssertionError("the probe did not print the platform= line:\n%s" % text_of(proc))


def missing_about_items(about_text, version, qt_build, qt_runtime, platform):
    required = [
        ("the version (the one --version reports)", version),
        ("the Qt build version", "build %s" % qt_build),
        ("the Qt runtime version", "runtime %s" % qt_runtime),
        ("the platform", "platform: %s" % platform),
        ("the license text of the MIT license of this project", "licenses/LICENSE"),
        ("the third-party notices (the one place the license texts come from)", "licenses/THIRD_PARTY_NOTICES"),
        ("the LGPLv3 text of Qt", "licenses/Qt-LGPL-3.0.txt"),
        ("the GPLv3 text of Qt (on top of the LGPLv3 one)", "licenses/Qt-GPL-3.0.txt"),
        ("the source-offer path of Qt (the obligation of the LGPLv3)", PACKER_SOURCE_OFFER),
    ]
    return [(what, needle) for what, needle in required if needle not in about_text]


def same_source_problem(help_stdout, payload):
    if not payload.strip():
        return "the window path carries **not one byte of payload** (Help → 用法 received no text at all)"
    if payload == help_stdout:
        return None
    expected = help_stdout.split("\n")
    actual = payload.split("\n")
    for number in range(max(len(expected), len(actual))):
        left = expected[number] if number < len(expected) else "<no such line>"
        right = actual[number] if number < len(actual) else "<no such line>"
        if left != right:
            return ("the payload of Help → 用法 is **not the same copy** as the stdout of mmdm_gui --help: it drifts from line %d on: "
                    "--help is %r, in the window it is %r (payload %d bytes / --help %d bytes)"
                    % (number + 1, left, right, len(payload), len(help_stdout)))
    return ("the payload of Help → 用法 differs from the stdout of mmdm_gui --help word for word, but a line-by-line comparison shows no difference (line endings?"
            " payload %d bytes / --help %d bytes)" % (len(payload), len(help_stdout)))


def package_license_mapping():
    with open(os.path.join(ROOT, PACKER.replace("/", os.sep)), encoding="utf-8") as handle:
        recipe = handle.read()
    return {match.group("package"): match.group("source")[len("repo:"):]
            for match in PACKER_ENTRY.finditer(recipe)}


def license_file_problems(about_text):
    problems = []
    mapping = package_license_mapping()
    for package in REPO_LICENSE_FILES:
        if package not in about_text:
            continue
        if package not in mapping:
            problems.append("%s (the packaging recipe %s has no mapping for it => that copy will not appear in the package)" % (package, PACKER))
            continue
        source = mapping[package]
        if not os.path.isfile(os.path.join(ROOT, source.replace("/", os.sep))):
            problems.append("%s <- %s (the repository file the recipe points at is not there)" % (package, source))
    return problems


def setUpModule():
    warm_probe(HELP_USAGE, HELP_ABOUT)


class TheUsageTextHasOneSourceTest(unittest.TestCase):
    """用法那一份载荷、帮助面板里的副本、状态栏里折成一行的副本，与命令行 --help 是同一批字节。
    反证在同一条用例里：把载荷改一个字节，那个判定必须红并说清从哪一行起漂了。"""

    @classmethod
    def setUpClass(cls):
        cls.help = run_raw("--help")
        cls.probe = run_probe(HELP_USAGE)
        cls.help_text = cls.help.stdout
        cls.payload, cls.begin = payload_block(cls.probe, 0, "usage")
        cls.help_line = help_lines(cls.probe)[0]

    def test_the_usage_payload_is_byte_identical_to_the_command_line_help(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))
        self.assertNotIn("[FAIL]", text_of(self.probe))
        self.assertGreater(len(self.payload.encode("utf-8")), 600,
                           "the payload is too short to be that help:\n%s" % text_of(self.probe))
        problem = same_source_problem(self.help_text, self.payload)
        self.assertIsNone(problem, problem)

        #   这一份读数自己的两把尺要一致：字节数 / 行数 / sha256 三格与载荷对得上，探针报的那一格 sha256
        #   与 --help 的 stdout 对得上。
        self.assertEqual(int(self.begin["bytes"]), len(self.payload.encode("utf-8")),
                         "the payload byte count disagrees with the [HELP-PAYLOAD] line:\n%s" % text_of(self.probe))
        self.assertEqual(int(self.begin["lines"]), len(self.payload.splitlines()),
                         "the payload line count disagrees with the [HELP-PAYLOAD] line:\n%s" % text_of(self.probe))
        self.assertEqual(self.begin["sha256"], sha256_text(self.payload),
                         "the sha256 of the payload does not match that probe line (two rulers disagree?)")
        self.assertEqual(self.help_line["payload_sha256"], sha256_text(self.help_text),
                         "the payload_sha256 the probe reports does not match the stdout of mmdm_gui --help: %s"
                         % self.help_line["raw"])

        #   窗口那一层：面板里读得回来，状态栏里也带着它。
        self.assertEqual(self.help_line["kind"], "usage", self.help_line["raw"])
        self.assertEqual(self.help_line["panel_found"], "1",
                         "the two objectNames of the help panel are not on the tree (%s / %s): %s"
                         % (HELP_DOCK, HELP_TEXT, self.help_line["raw"]))
        self.assertEqual(self.help_line["panel_text_matches_payload"], "1",
                         "the live widget text in the help panel is not the same copy as the payload in the verdict: %s" % self.help_line["raw"])
        self.assertEqual(self.help_line["panel_text_sha256"], self.help_line["payload_sha256"],
                         "the sha256 of the copy in the panel differs from the payload: %s" % self.help_line["raw"])
        self.assertEqual(self.help_line["statusbar_has_payload"], "1",
                         "the payload cannot be read in that status-bar line: %s" % self.help_line["raw"])
        status = status_of(self.probe, 0)["statusbar"]
        folded = flatten(self.payload)
        self.assertTrue(status.endswith(folded),
                        "that status-bar line cannot be read as the payload of Help → 用法:\n"
                        "  status bar %d bytes: %r\n  payload folded onto one line %d bytes: %r"
                        % (len(status), status[-200:], len(folded), folded[-200:]))
        self.assertIn(self.payload.splitlines()[0], status,
                      "not even the first line of the payload can be read in the status bar")

        #   反证：一个字节的漂移必须红。
        marker = "usage:"
        self.assertIn(marker, self.payload,
                      "this counter-evidence has no material on this machine (there is no usage: in the payload)")
        broken = self.payload.replace(marker, marker + " ", 1)
        problem = same_source_problem(self.help_text, broken)
        self.assertIsNotNone(problem, "after changing one byte of the payload the criterion is still green => it is vacuous")


class TheAboutTextCarriesEveryRequiredItemTest(unittest.TestCase):
    """About 里每一项都到达得了，而且它点名的许可证按打包配方真的会进包（盘上的配方与文件）。
    反证在同一条用例里：少一项 / 配方里没有那条映射，判定必须红并点名。"""

    @classmethod
    def setUpClass(cls):
        cls.probe = run_probe(HELP_ABOUT)
        cls.payload, cls.begin = payload_block(cls.probe, 0, "about")
        cls.help_line = help_lines(cls.probe)[0]
        cls.version, cls.qt_build, cls.qt_runtime = version_facts()
        cls.platform = platform_fact(cls.probe)

    def test_every_required_item_is_reachable_and_will_really_be_packaged(self):
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))
        self.assertNotIn("[FAIL]", text_of(self.probe))
        self.assertEqual(self.platform, "offscreen",
                         "this file runs headless (the probe reports platform=%s) -- the About cell has to follow it" % self.platform)
        missing = missing_about_items(self.payload, self.version, self.qt_build, self.qt_runtime,
                                      self.platform)
        self.assertEqual(missing, [],
                         "these items are missing from About (each one has to be reachable): %s\npayload:\n%s" % (missing, self.payload))
        problems = license_file_problems(self.payload)
        self.assertEqual(problems, [],
                         "About names these license texts, but by the packaging recipe they never reach the package / are not in the repository: %s"
                         % problems)
        with open(os.path.join(ROOT, PACKER.replace("/", os.sep)), encoding="utf-8") as handle:
            recipe = handle.read()
        self.assertIn(PACKER_SOURCE_OFFER, recipe,
                      "the packaging recipe (%s) has no %s => the source-offer path that About names never appears in the package"
                      % (PACKER, PACKER_SOURCE_OFFER))
        self.assertEqual(self.help_line["panel_text_matches_payload"], "1",
                         "the live widget text in the help panel is not the same copy as the payload in the verdict: %s" % self.help_line["raw"])
        self.assertEqual(self.help_line["statusbar_has_payload"], "1",
                         "the payload cannot be read in that status-bar line: %s" % self.help_line["raw"])

        #   反证：删掉一项，同一张表必须点名它。
        victim = "licenses/Qt-SOURCE-OFFER.txt"
        trimmed = self.payload.replace(PACKER_SOURCE_OFFER, "<gone>")
        self.assertNotEqual(trimmed, self.payload, "the counter-evidence removed nothing => it spins on nothing")
        named = missing_about_items(trimmed, self.version, self.qt_build, self.qt_runtime, self.platform)
        self.assertTrue(named, "after dropping the source offer from About the verdict is still green => it is vacuous")
        self.assertIn(victim, " ".join(needle for _what, needle in named))


class NoModalWhenHeadlessTest(unittest.TestCase):
    """无头时那两个帮助命令走 log-only：一个面板都不许亮（模态 exec() 会永远等下去），理由点名无头这个成因。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(HELP_USAGE, HELP_ABOUT)
        cls.lines = help_lines(cls.proc)

    def test_headless_decides_log_only_and_lights_no_panel(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertNotIn("[FAIL]", text_of(self.proc))
        self.assertEqual([fields["kind"] for fields in self.lines], ["usage", "about"],
                         "the kind of the two Help commands is wrong: %s" % [f["raw"] for f in self.lines])
        for fields in self.lines:
            self.assertEqual(fields["platform"], "offscreen", fields["raw"])
            self.assertEqual(fields["headless"], "1", fields["raw"])
            self.assertEqual(fields["display"], "log-only",
                             "headless, the display decision has to be log-only (a modal exec() would wait forever): %s"
                             % fields["raw"])
            self.assertGreaterEqual(int(fields["display_calls"]), 1, fields["raw"])
            for needle in ("headless", "offscreen"):
                self.assertIn(needle, fields["reason"],
                              "the reason has to name the cause \"headless / offscreen\": %s" % fields["raw"])
            self.assertEqual(fields["shown"], "0", "headless, **not one panel may light up**: %s" % fields["raw"])
            self.assertEqual(fields["panel_visible"], "0", "headless, no panel may be visible: %s" % fields["raw"])
            self.assertEqual(fields["panel_found"], "1",
                             "the panel widgets have to be on the tree (just not lit): %s" % fields["raw"])


class HelpRefusesAnUnrecognisedExtraArgumentTest(unittest.TestCase):
    """多给 --help 一个参数是拒绝：rc=2、点名那个多余的东西、stdout 为空（拒绝 = 什么都没做）；
    而 --help <入口表里声明的那个入口> 照旧渲染那个入口自己的页。"""

    DECLARED_ENTRY = "python"

    def test_a_surplus_argument_is_refused_by_name_and_nothing_is_printed(self):
        accepted = run_raw("--help")
        self.assertEqual(accepted.returncode, 0, text_of(accepted))
        self.assertTrue(accepted.stdout.strip(), "mmdm_gui --help printed nothing")
        for surplus in ("junk", "--no-such-flag", "--model"):
            with self.subTest(surplus=surplus):
                proc = run_raw("--help", surplus)
                blob = text_of(proc)
                self.assertEqual(proc.returncode, 2,
                                 "the surplus %r was not refused with rc=2 (rc=%d): %s"
                                 % (surplus, proc.returncode, blob))
                self.assertIn(surplus, blob, "the refusal does not name the surplus %r: %s" % (surplus, blob))
                self.assertEqual(proc.stdout, "",
                                 "the refusal means nothing was done: stdout must not carry half a screen of help\n%s" % proc.stdout)
                self.assertNotIn(surplus, text_of(accepted))
        helped = run_raw("--help", self.DECLARED_ENTRY)
        self.assertEqual(helped.returncode, 0, text_of(helped))
        self.assertTrue(helped.stdout.strip(), "the --help of that entry in the registry is empty")


if __name__ == "__main__":
    unittest.main()
