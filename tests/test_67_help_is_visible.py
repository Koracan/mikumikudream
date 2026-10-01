#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 11（.scratch/gui-wiring/issues/11-help-must-be-visible.md）：
**Help 的「用法」「关于」真的有用（点下去看得见）**。

病根（票面 §为什么，读代码确认过）：AppSession::help_usage() / help_about() 确实返回 ok=1 与一段
message、也确实记了一行命令日志 —— **可是窗口里没有任何东西显示它**：状态栏那一行只放会话状态，
那段话的唯一消费者是探针。这就是"只有探针看得见的功能"：命令是好的，**接线**缺了最后一步。

本文件钉四件事（每条都有会失败的路径）：
  ① **一处来源**：Help → 用法 显示的载荷与 mmdm_gui --help 的 stdout **逐字节相同**
     （判据 = 两边的 sha256 + 逐字文本；漂一个字就红）；
  ② **关于**里有四样（版本 / Qt build+runtime / 平台 / 许可与源码获取路径）—— 每样一条判据，
     缺哪一项就在红里点名哪一项；期望值来自产品的**另一条**出口（--version / 探针的 platform=）；
  ③ **无头不弹框**：显示决策是**纯函数** help_display_decision(平台, 窗口是否可见) 的结论，
     探针打出它对三种输入组合的真值表；无头下结论必须是 log-only + 点名理由 + 面板没亮；
  ④ **状态栏看得见**：无头下触发之后，状态栏那一行（**活控件**文本）里读得到载荷（不是只进日志）。

★ 反证（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；两条共用下面**同一个**判据函数）★
  A 把用法文本换成**手抄的第二份**并让它漂一行 ⇒ ① 红（same_source_problem()）；
  B 把关于文本里的许可路径删掉 ⇒ ② 红（missing_about_items() 点名缺哪一项）。
  两条的原始输出记在票面 Comments。

跳过与红的分界（与票 13/59/65 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由与候选路径由 test_13_gui_shell 给）；
  * 本文件**不需要** miku / lamb（Help 那两项与模型无关）⇒ 没有 require_* 的红。
"""
import hashlib
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 探针的跑法与解析**只有一份**（票 59 的实现）：本文件借它，不抄第二份。
from test_59_window_wiring import run_probe, run_raw, text_of  # noqa: E402

# ---- 探针的行（schema 固定：谁把字段删了/改名了，这些正则先红）----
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

# 票 11 的纯函数对三种输入组合的结论（**本文件自己写一份**：判据不许从实现里抄）。
TRUTH_TABLE = "headless:log-only,hidden:log-only,window:show"
# 帮助面板的两个 objectName（本票新增；**不进** key_widgets()：那张表要求"可见"，而它默认隐藏）。
HELP_DOCK = "mmdm_dock_help"
HELP_TEXT = "mmdm_help_text"
# 「关于」里必须够得着的许可与源码获取路径（ADR-0005 的义务：便携包 licenses/ 那一套）。
REPO_LICENSE_FILES = ("licenses/LICENSE", "licenses/THIRD_PARTY_NOTICES",
                      "licenses/Qt-LGPL-3.0.txt", "licenses/Qt-GPL-3.0.txt")
PACKER = "tools/portable_common.py"          # 把 licenses/Qt-SOURCE-OFFER.txt 放进包里的那一份配方
PACKER_SOURCE_OFFER = "licenses/Qt-SOURCE-OFFER.txt"
#: 配方里那条「包内路径 <- 仓库里的哪一份」清单（licenses/ 的每一份都是这么来的）。
PACKER_ENTRY = re.compile(r'\("(?P<package>licenses/[^"]+)",\s*"(?P<source>repo:[^"]+)"\)')


def sha256_text(text):
    """Python 自己算（不听自报）：与产品里那一把尺子（mmdm::Sha256）对账。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def flatten(text):
    """多行 -> 一行：与 gui/usage_text.h 的 one_line() **同一条规则**（状态栏只放一行）。"""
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
    """[HELP-PAYLOAD] begin/end 之间那段**逐字**载荷（末尾补上那个换行）。"""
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
    """**不要 strip 这一行**：载荷折成一行之后末尾是 " / "（那个空格也是内容的一部分；
    strip 掉就等于偷偷放宽容差 —— "状态栏里逐字读得到载荷"这条判据会被它弄成空转）。"""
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
    """期望值来自产品的**另一条**出口：--version（版本 / Qt build+runtime）。"""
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
    """期望值来自产品的另一条出口：探针自己的 platform= 那一格（**不是**测试猜的）。"""
    for line in proc.stdout.split("\n"):
        match = PROBE_INFO.match(line.strip())
        if match:
            return match.group("platform")
    raise AssertionError("探针没有打出 platform= 那一行：\n%s" % text_of(proc))


def missing_about_items(about_text, version, qt_build, qt_runtime, platform):
    """② 的**唯一**判据函数（正控与反证 B 共用）：关于文本里每一项都要够得着。

    返回 [(缺的那一项, 找过的那个字符串)]（空 = 绿）—— 缺哪一项就点名哪一项。
    """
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
    """① 的**唯一**判据函数（正控与反证 A 共用）。返回 None（绿）或点名的话（红）。"""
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
    """从打包配方里读「包内路径 <- 仓库里的哪一份」（唯一出处：tools/portable_common.py 的清单）。

    为什么要有这一层：包内路径与仓库路径**不是同一个**（licenses/LICENSE 是包里的名字，仓库里那份
    叫 LICENSE）—— 只有按配方那份映射去查，"关于"点名的路径才真的指得着东西。
    """
    with open(os.path.join(ROOT, PACKER.replace("/", os.sep)), encoding="utf-8") as handle:
        recipe = handle.read()
    return {match.group("package"): match.group("source")[len("repo:"):]
            for match in PACKER_ENTRY.finditer(recipe)}


def license_file_problems(about_text):
    """「关于」点名的许可正文必须在包里真的会出现（点名的东西不在 ⇒ 那句话是空的）。

    判据分两层：① 打包配方里有这条映射；② 映射指的那份仓库文件真的在。
    licenses/Qt-SOURCE-OFFER.txt 是**打包时生成**的（不在仓库里）⇒ 由 test_the_source_offer_path...
    那一条判"配方里有它"。
    """
    problems = []
    mapping = package_license_mapping()
    for package in REPO_LICENSE_FILES:
        if package not in about_text:
            continue                      # 「关于」没点名它 ⇒ 由 missing_about_items() 点名
        if package not in mapping:
            problems.append("%s（打包配方 %s 里没有这条映射 ⇒ 包里不会出现这一份）" % (package, PACKER))
            continue
        source = mapping[package]
        if not os.path.isfile(os.path.join(ROOT, source.replace("/", os.sep))):
            problems.append("%s <- %s（配方指的那份仓库文件不在）" % (package, source))
    return problems


# ---------------------------------------------------------------- ① 一处来源（用法 == --help）
class TheUsageTextHasOneSourceTest(unittest.TestCase):
    """Help → 用法 显示的载荷 == mmdm_gui --help 的 stdout（逐字节；漂一个字就红）。"""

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
        """framing 自检：bytes / lines / sha256 三格与那段原文对得上（判据不是空转）。"""
        self.assertEqual(int(self.begin["bytes"]), len(self.payload.encode("utf-8")),
                         "载荷字节数与 [HELP-PAYLOAD] 那一行不符：\n%s" % text_of(self.probe))
        self.assertEqual(int(self.begin["lines"]), len(self.payload.splitlines()),
                         "载荷行数与 [HELP-PAYLOAD] 那一行不符：\n%s" % text_of(self.probe))
        self.assertEqual(self.begin["sha256"], sha256_text(self.payload),
                         "载荷的 sha256 与探针那一行不符（两把尺子不一致？）")

    def test_the_probe_itself_says_the_payload_matches_the_help_output(self):
        """第二条独立通道：探针里的 payload_sha256（C++ 的 mmdm::Sha256）== Python 算的 --help。"""
        self.assertEqual(self.help_line["payload_sha256"], sha256_text(self.help_text),
                         "探针报的 payload_sha256 与 mmdm_gui --help 的 stdout 对不上：%s"
                         % self.help_line["raw"])

    def test_the_two_sides_are_not_both_empty(self):
        """判据不许空转：两边都非空、都是那一份真用法（有 --help 才有的那些开关）。"""
        self.assertGreater(len(self.payload.encode("utf-8")), 2000, "载荷太短，不像用法文本")
        self.assertGreater(len(self.payload.splitlines()), 100, "载荷行数太少，不像用法文本")
        for needle in ("用法：mmdm_gui", "--window-probe", "--screenshot-size", "--rhi-probe"):
            self.assertIn(needle, self.payload, "载荷里缺 %r（这不是那份用法）" % needle)

    def test_a_one_character_drift_would_red_the_criterion(self):
        """判据自己能被弄红（反证 A 在源码上真做；这里先证明这条判据不是恒绿）。"""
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


# ---------------------------------------------------------------- ② 关于里的四样
class TheAboutTextCarriesEveryRequiredItemTest(unittest.TestCase):
    """版本 / Qt build+runtime / 平台 / 许可与源码获取路径 —— 每样一条判据，缺一项就点名。"""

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
        """期望值不许是本文件猜的：版本与 Qt 来自 --version，平台来自探针自己的 platform= 那一格。"""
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
        """licenses/Qt-SOURCE-OFFER.txt 是**打包时生成**的（不在仓库里）⇒ 判"配方里有它"。"""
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


# ---------------------------------------------------------------- ③ 无头不弹框（纯函数的结论）
class NoModalWhenHeadlessTest(unittest.TestCase):
    """显示决策是纯函数 help_display_decision(平台, 窗口是否可见) 的结论；无头 ⇒ 只记日志。"""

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
        """纯函数的三种输入组合：无头（哪怕窗口"可见"）⇒ log-only；真平台 + 窗口可见 ⇒ show。"""
        for fields in self.lines:
            self.assertEqual(fields["truth_table"], TRUTH_TABLE,
                             "纯函数的真值表漂了：%s" % fields["raw"])

    def test_the_probe_judgement_is_not_vacuous(self):
        """探针自己的 ⑤ 条判据会红：这里判的是"它现在真的绿"（红的那一次在票面 Comments 的反证里）。"""
        self.assertNotIn("[FAIL]", text_of(self.proc))
        self.assertEqual(self.proc.returncode, 0, text_of(self.proc))


# ---------------------------------------------------------------- ④ 状态栏看得见
class TheStatusBarCarriesTheConclusionTest(unittest.TestCase):
    """无头下触发之后，状态栏那一行（**活控件**文本）里读得到载荷 —— 不是只进日志。"""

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
        """票 01 的契约不动：成功 ⇒ 状态栏以「会话：」开头（Help 的载荷接在后面）。"""
        for index in (0, 1):
            status = status_of(self.proc, index)["statusbar"]
            self.assertTrue(status.startswith("会话："),
                            "状态栏前缀不再是会话状态那一行：%r" % status[:120])

    def test_the_first_line_of_the_payload_is_readable_too(self):
        for index, kind in ((0, "usage"), (1, "about")):
            status = status_of(self.proc, index)["statusbar"]
            first = self.payloads[kind].splitlines()[0]
            self.assertIn(first, status, "状态栏里连载荷第一行都读不到：%r" % first)


# ---------------------------------------------------------------- 失败路径
class FailurePathsTest(unittest.TestCase):
    """无头触发 ⇒ 只记日志那一支并说明为什么；未知动作名 ⇒ 点名拒绝。"""

    def test_an_unknown_action_name_is_refused_by_name(self):
        proc = run_probe("trigger:mmdm_action_no_such_help")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "未知动作名必须在**解析期**点名拒绝（rc=2）：\n%s" % blob)
        self.assertIn("mmdm_action_no_such_help", blob)
        self.assertIn("不在动作清单", blob, "拒绝文本要点名「不在动作清单（app_actions()）里」：\n%s" % blob)
        self.assertIn("mmdm_action_help_usage", blob, "拒绝文本要把清单列出来（含那两个 Help 项）：\n%s" % blob)

    def test_a_run_without_help_ops_prints_no_help_evidence(self):
        """那条证据是**跟着 Help 命令**走的（不是每条命令都印一遍、也不是恒印）。"""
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


# ---------------------------------------------------------------- 契约
class ContractTest(unittest.TestCase):
    """动作清单只**增**不减（本票一项都没加）；key widgets 13/13 一个字没动；每条 trigger 恰好一行。"""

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
        """帮助面板**不**进 key_widgets()（那张表要求"可见"，而它默认隐藏）⇒ 13/13 一个数字没动。"""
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
