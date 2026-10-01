#!/usr/bin/env python3
import hashlib
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_59_window_wiring import run_probe as probe_process  # noqa: E402
from test_59_window_wiring import run_raw, text_of  # noqa: E402

# 这本账只在本模块内共享：同一串 op 只起一次进程。
# 能共用一次启动的只有两种请求，两种都逐条 op 相同：命令行逐字一样的，
# 以及某一串**显式预热**过的 op 的前缀 —— 那条前缀本来就跑在那一次里，[STEP] 的序号也一一对上。
# 键里带上注入与平台：注入是判据的自变量，换了就是另一次实验。
# 会落产物的 op 不进账：第二次调用要的是**新产物**，不是上一次那一个。
PROBE_RUNS = {}
PRODUCT_OPS = ("save-project:", "export-baked-vmd:", "dump-bones:")


def probe_key(kwargs):
    extra = tuple(sorted((kwargs.get("env") or {}).items()))
    inherited = tuple(sorted((name, value) for name, value in os.environ.items()
                             if name.startswith("MMDM_")))
    return (kwargs.get("profile", "none"), extra, inherited)


def remember(ops, kwargs, proc, serves_prefixes):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return
    PROBE_RUNS.setdefault(probe_key(kwargs), []).append((tuple(ops), proc, serves_prefixes))


def run_probe(*ops, **kwargs):
    for recorded, proc, serves_prefixes in PROBE_RUNS.get(probe_key(kwargs), ()):
        if recorded == tuple(ops) or (serves_prefixes and recorded[:len(ops)] == tuple(ops)):
            return proc
    proc = probe_process(*ops, **kwargs)
    remember(ops, kwargs, proc, False)
    return proc


def warm_probe(*ops, **kwargs):
    """先把一串长的跑掉：之后同一段前缀的短请求直接拿这一次的输出，不再起进程。"""
    proc = probe_process(*ops, **kwargs)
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
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")

TRUTH_TABLE = "headless:log-only,hidden:log-only,window:show"
HELP_DOCK = "mmdm_dock_help"
HELP_TEXT = "mmdm_help_text"
REPO_LICENSE_FILES = ("licenses/LICENSE", "licenses/THIRD_PARTY_NOTICES",
                      "licenses/Qt-LGPL-3.0.txt", "licenses/Qt-GPL-3.0.txt")
PACKER = "tools/portable_common.py"
PACKER_SOURCE_OFFER = "licenses/Qt-SOURCE-OFFER.txt"
PACKER_ENTRY = re.compile(r'\("(?P<package>licenses/[^"]+)",\s*"(?P<source>repo:[^"]+)"\)')


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
        raise AssertionError("探针没有打出 op %d kind=%s 的 [HELP-PAYLOAD] begin 行：\n%s"
                             % (index, kind, text_of(proc)))
    position, fields = start
    collected = []
    for line in lines[position + 1:]:
        match = HELP_END.match(line.strip())
        if match and int(match.group("index")) == index and match.group("kind") == kind:
            return "\n".join(collected) + "\n", fields
        collected.append(line)
    raise AssertionError("探针没有打出 op %d kind=%s 的 [HELP-PAYLOAD] end 行：\n%s"
                         % (index, kind, text_of(proc)))


def status_of(proc, index):
    for line in proc.stdout.split("\n"):
        match = STATUS_LINE.match(line)
        if match and int(match.group("index")) == index:
            fields = match.groupdict()
            fields["raw"] = line
            return fields
    raise AssertionError("探针没有打出第 %d 条 op 的 [STATUS] 行：\n%s" % (index, text_of(proc)))


def action_lines(proc):
    out = {}
    for line in proc.stdout.split("\n"):
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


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
        raise AssertionError("mmdm_gui --version 没有给出可用的版本 / Qt 事实（rc=%d）：\n%s"
                             % (proc.returncode, blob))
    return version, qt[0], qt[1]


def platform_fact(proc):
    for line in proc.stdout.split("\n"):
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.group("platform")
    raise AssertionError("探针没有打出 platform= 那一行：\n%s" % text_of(proc))


def missing_about_items(about_text, version, qt_build, qt_runtime, platform):
    required = [
        ("版本（--version 说的那一份）", version),
        ("Qt build 版本", "build %s" % qt_build),
        ("Qt runtime 版本", "runtime %s" % qt_runtime),
        ("平台", "平台：%s" % platform),
        ("本项目 MIT 的许可正文", "licenses/LICENSE"),
        ("第三方声明（许可正文的唯一出处）", "licenses/THIRD_PARTY_NOTICES"),
        ("Qt 的 LGPLv3 正文", "licenses/Qt-LGPL-3.0.txt"),
        ("Qt 的 GPLv3 正文（LGPLv3 叠在它上面）", "licenses/Qt-GPL-3.0.txt"),
        ("Qt 源码获取路径（LGPLv3 的义务）", PACKER_SOURCE_OFFER),
    ]
    return [(what, needle) for what, needle in required if needle not in about_text]


def same_source_problem(help_stdout, payload):
    if not payload.strip():
        return "窗口那条路**一个字节的载荷都没有**（Help → 用法 没接到任何文本上）"
    if payload == help_stdout:
        return None
    expected = help_stdout.split("\n")
    actual = payload.split("\n")
    for number in range(max(len(expected), len(actual))):
        left = expected[number] if number < len(expected) else "<没有这一行>"
        right = actual[number] if number < len(actual) else "<没有这一行>"
        if left != right:
            return ("Help → 用法 的载荷与 mmdm_gui --help 的 stdout **不是同一份**：第 %d 行起就漂了 —— "
                    "--help 是 %r，窗口里是 %r（载荷 %d 字节 / --help %d 字节）"
                    % (number + 1, left, right, len(payload), len(help_stdout)))
    return ("Help → 用法 的载荷与 mmdm_gui --help 的 stdout 逐字不同，但逐行比又看不出差别（行尾？"
            "载荷 %d 字节 / --help %d 字节）" % (len(payload), len(help_stdout)))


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
            problems.append("%s（打包配方 %s 里没有这条映射 ⇒ 包里不会出现这一份）" % (package, PACKER))
            continue
        source = mapping[package]
        if not os.path.isfile(os.path.join(ROOT, source.replace("/", os.sep))):
            problems.append("%s <- %s（配方指的那份仓库文件不在）" % (package, source))
    return problems


def setUpModule():
    # 本模块三条 Help 命令要的是同一串 op 的两个前缀，整模块跑时先起那一次最长的。
    warm_probe("trigger:mmdm_action_help_usage", "trigger:mmdm_action_help_about")


class TheUsageTextHasOneSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.help = run_raw("--help")
        cls.probe = run_probe("trigger:mmdm_action_help_usage")
        cls.help_text = cls.help.stdout
        cls.payload, cls.begin = payload_block(cls.probe, 0, "usage")
        cls.help_line = help_lines(cls.probe)[0]

    def test_both_paths_are_green(self):
        self.assertEqual(self.help.returncode, 0, text_of(self.help))
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))
        self.assertNotIn("[FAIL]", text_of(self.probe))

    def test_the_usage_payload_is_byte_identical_to_the_command_line_help(self):
        problem = same_source_problem(self.help_text, self.payload)
        self.assertIsNone(problem, problem)

    def test_the_payload_block_is_self_consistent(self):
        self.assertEqual(int(self.begin["bytes"]), len(self.payload.encode("utf-8")),
                         "载荷字节数与 [HELP-PAYLOAD] 那一行不符：\n%s" % text_of(self.probe))
        self.assertEqual(int(self.begin["lines"]), len(self.payload.splitlines()),
                         "载荷行数与 [HELP-PAYLOAD] 那一行不符：\n%s" % text_of(self.probe))
        self.assertEqual(self.begin["sha256"], sha256_text(self.payload),
                         "载荷的 sha256 与探针那一行不符（两把尺子不一致？）")

    def test_the_probe_itself_says_the_payload_matches_the_help_output(self):
        self.assertEqual(self.help_line["payload_sha256"], sha256_text(self.help_text),
                         "探针报的 payload_sha256 与 mmdm_gui --help 的 stdout 对不上：%s"
                         % self.help_line["raw"])

    def test_the_two_sides_are_not_both_empty(self):
        self.assertGreater(len(self.payload.encode("utf-8")), 2000, "载荷太短，不像用法文本")
        self.assertGreater(len(self.payload.splitlines()), 100, "载荷行数太少，不像用法文本")
        for needle in ("用法：mmdm_gui", "--window-probe", "--screenshot-size", "--rhi-probe"):
            self.assertIn(needle, self.payload, "载荷里缺 %r（这不是那份用法）" % needle)

    def test_a_one_character_drift_would_red_the_criterion(self):
        broken = self.payload.replace("用法：mmdm_gui", "用法：mmdm_gui ", 1)
        problem = same_source_problem(self.help_text, broken)
        self.assertIsNotNone(problem, "把载荷改一个字节之后判据还是绿的 ⇒ 它是空转的")
        self.assertIn("不是同一份", problem)

    def test_the_panel_and_the_status_bar_hold_that_very_payload(self):
        self.assertEqual(self.help_line["kind"], "usage", self.help_line["raw"])
        self.assertEqual(self.help_line["panel_found"], "1",
                         "帮助面板的两个 objectName 不在树上（%s / %s）：%s"
                         % (HELP_DOCK, HELP_TEXT, self.help_line["raw"]))
        self.assertEqual(self.help_line["panel_text_matches_payload"], "1",
                         "帮助面板里的活控件文本与结论里的载荷不是同一份：%s" % self.help_line["raw"])
        self.assertEqual(self.help_line["panel_text_sha256"], self.help_line["payload_sha256"],
                         "面板里那一份的 sha256 与载荷不同：%s" % self.help_line["raw"])
        self.assertEqual(self.help_line["statusbar_has_payload"], "1",
                         "状态栏那一行里读不到载荷：%s" % self.help_line["raw"])


class TheAboutTextCarriesEveryRequiredItemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.probe = run_probe("trigger:mmdm_action_help_about")
        cls.payload, cls.begin = payload_block(cls.probe, 0, "about")
        cls.help_line = help_lines(cls.probe)[0]
        cls.version, cls.qt_build, cls.qt_runtime = version_facts()
        cls.platform = platform_fact(cls.probe)

    def test_the_about_command_is_green(self):
        self.assertEqual(self.probe.returncode, 0, text_of(self.probe))
        self.assertNotIn("[FAIL]", text_of(self.probe))

    def test_every_required_item_is_reachable(self):
        missing = missing_about_items(self.payload, self.version, self.qt_build, self.qt_runtime,
                                      self.platform)
        self.assertEqual(missing, [],
                         "「关于」里缺这些项（每样都要够得着）：%s\n载荷：\n%s" % (missing, self.payload))

    def test_the_expected_values_come_from_the_products_own_other_exits(self):
        self.assertTrue(self.version, "--version 没给出版本")
        self.assertTrue(self.qt_build and self.qt_runtime, "--version 没给出 Qt 版本")
        self.assertEqual(self.platform, "offscreen",
                         "本文件跑的是无头（探针报的 platform=%s）—— 关于里那一格要跟着它" % self.platform)

    def test_the_license_files_the_about_box_names_will_really_be_in_the_package(self):
        problems = license_file_problems(self.payload)
        self.assertEqual(problems, [],
                         "「关于」点名了这些许可正文，可按打包配方它们到不了包里 / 仓库里没有：%s"
                         % problems)

    def test_the_source_offer_path_is_the_one_the_packer_generates(self):
        with open(os.path.join(ROOT, PACKER.replace("/", os.sep)), encoding="utf-8") as handle:
            recipe = handle.read()
        self.assertIn(PACKER_SOURCE_OFFER, recipe,
                      "打包配方（%s）里没有 %s ⇒ 「关于」点名的源码获取路径在包里根本不会出现"
                      % (PACKER, PACKER_SOURCE_OFFER))

    def test_the_panel_and_the_status_bar_hold_that_very_payload(self):
        self.assertEqual(self.help_line["kind"], "about", self.help_line["raw"])
        self.assertEqual(self.help_line["panel_text_matches_payload"], "1",
                         "帮助面板里的活控件文本与结论里的载荷不是同一份：%s" % self.help_line["raw"])
        self.assertEqual(self.help_line["statusbar_has_payload"], "1",
                         "状态栏那一行里读不到载荷：%s" % self.help_line["raw"])


class NoModalWhenHeadlessTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_help_usage", "trigger:mmdm_action_help_about")
        cls.lines = help_lines(cls.proc)

    def test_both_help_commands_went_through_the_display_decision(self):
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))
        self.assertEqual(len(self.lines), 2, "两条 Help 命令各要一行 [HELP]：\n%s" % text_of(self.proc))
        self.assertEqual([fields["kind"] for fields in self.lines], ["usage", "about"],
                         "两条 Help 命令的 kind 不对：%s" % [f["raw"] for f in self.lines])

    def test_headless_decides_log_only_and_says_why(self):
        for fields in self.lines:
            self.assertEqual(fields["platform"], "offscreen", fields["raw"])
            self.assertEqual(fields["headless"], "1", fields["raw"])
            self.assertEqual(fields["display"], "log-only",
                             "无头下显示决策必须是 log-only（票 02 的规矩：模态 exec() 会永远等下去）：%s"
                             % fields["raw"])
            self.assertTrue(fields["reason"].strip(), "log-only 必须点名为什么：%s" % fields["raw"])
            for needle in ("无头", "offscreen"):
                self.assertIn(needle, fields["reason"],
                              "理由里要点名「无头 / offscreen」这个原因：%s" % fields["raw"])

    def test_headless_shows_no_panel(self):
        for fields in self.lines:
            self.assertGreaterEqual(int(fields["display_calls"]), 1, fields["raw"])
            self.assertEqual(fields["shown"], "0", "无头下**一个面板都不许亮**：%s" % fields["raw"])
            self.assertEqual(fields["panel_visible"], "0", "无头下面板不许可见：%s" % fields["raw"])
            self.assertEqual(fields["panel_found"], "1",
                             "面板控件要在树上（只是不亮）：%s" % fields["raw"])

    def test_the_truth_table_is_the_documented_one(self):
        for fields in self.lines:
            self.assertEqual(fields["truth_table"], TRUTH_TABLE,
                             "纯函数的真值表漂了：%s" % fields["raw"])

    def test_the_probe_judgement_is_not_vacuous(self):
        self.assertNotIn("[FAIL]", text_of(self.proc))
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))


class TheStatusBarCarriesTheConclusionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_help_usage", "trigger:mmdm_action_help_about")
        cls.payloads = {kind: payload_block(cls.proc, index, kind)[0]
                        for index, kind in ((0, "usage"), (1, "about"))}

    def test_the_status_bar_ends_with_the_folded_payload(self):
        for index, kind in ((0, "usage"), (1, "about")):
            status = status_of(self.proc, index)["statusbar"]
            folded = flatten(self.payloads[kind])
            self.assertTrue(status.endswith(folded),
                            "状态栏那一行里读不到 Help → %s 的载荷（票 11 的病根：结论只进了日志）：\n"
                            "  状态栏 %d 字节：%r\n  载荷折成一行 %d 字节：%r"
                            % (kind, len(status), status[-200:], len(folded), folded[-200:]))

    def test_the_session_line_is_still_the_prefix(self):
        for index in (0, 1):
            status = status_of(self.proc, index)["statusbar"]
            self.assertTrue(status.startswith("会话："),
                            "状态栏前缀不再是会话状态那一行：%r" % status[:120])

    def test_the_first_line_of_the_payload_is_readable_too(self):
        for index, kind in ((0, "usage"), (1, "about")):
            status = status_of(self.proc, index)["statusbar"]
            first = self.payloads[kind].splitlines()[0]
            self.assertIn(first, status, "状态栏里连载荷第一行都读不到：%r" % first)


class FailurePathsTest(unittest.TestCase):
    def test_an_unknown_action_name_is_refused_by_name(self):
        proc = run_probe("trigger:mmdm_action_no_such_help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "未知动作名必须在**解析期**点名拒绝（rc=2）：\n%s" % blob)
        self.assertIn("mmdm_action_no_such_help", blob)
        self.assertIn("不在动作清单", blob, "拒绝文本要点名「不在动作清单（app_actions()）里」：\n%s" % blob)
        self.assertIn("mmdm_action_help_usage", blob, "拒绝文本要把清单列出来（含那两个 Help 项）：\n%s" % blob)

    def test_a_run_without_help_ops_prints_no_help_evidence(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotIn("[HELP]", text_of(proc), text_of(proc))
        self.assertNotIn("[HELP-PAYLOAD]", text_of(proc), text_of(proc))

    def test_the_headless_branch_names_the_platform_as_the_reason(self):
        proc = run_probe("trigger:mmdm_action_help_usage")
        fields = help_lines(proc)[0]
        self.assertEqual(fields["display"], "log-only", fields["raw"])
        self.assertIn("offscreen", fields["reason"], fields["raw"])
        self.assertIn("状态栏", fields["reason"],
                      "理由里要说清「结论去了哪里」（状态栏那一行）：%s" % fields["raw"])


class ContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_help_usage", "trigger:mmdm_action_help_about")
        cls.blob = text_of(cls.proc)

    def test_the_two_help_actions_are_still_there_with_their_commands(self):
        found = action_lines(self.proc)
        for name, command in (("mmdm_action_help_usage", "help_usage"),
                              ("mmdm_action_help_about", "help_about")):
            self.assertIn(name, found, "动作清单里少了 %s：\n%s" % (name, self.blob))
            self.assertEqual(found[name]["menu"], "mmdm_menu_help", found[name])
            self.assertEqual(found[name]["command"], command, found[name])
            self.assertEqual(found[name]["ticket"], "0", found[name])

    def test_the_key_widget_contract_is_untouched(self):
        self.assertIn("key widgets=13/13", self.blob, self.blob)

    def test_each_help_trigger_still_produces_exactly_one_log_line(self):
        from test_59_window_wiring import steps
        lines = steps(self.proc)
        self.assertEqual(len(lines), 2, "两条 trigger 各要一条 [STEP] 行：\n%s" % self.blob)
        for step in lines:
            self.assertEqual(step["log_delta"], "1",
                             "每条 trigger 恰好一行命令日志（票 01 的判据）：%s" % step["raw"])
            self.assertEqual(step["ok"], "1", step["raw"])


if __name__ == "__main__":
    unittest.main()
