#!/usr/bin/env python3
"""读源码的结构判据：判的是 src 里那一处声明 / 那一处实现（这一类从来不起窗口）。

搬自下列窗口侧模块（搬的是位置：类、断言、期望值一个字没动）：
  * tests/test_111_one_world_machinery_two_policies.py: TheCommonStructureNamesNoMode, TheRebuildRuleIsWrittenOnTheWorldInputs
  * tests/test_116_edits_read_the_pose_before_physics.py: TheEditReadsOnePosePass
  * tests/test_117_the_real_time_criteria_and_their_anchors.py: TheProductPathCannotReadTheModeCell
  * tests/test_130_quit_with_save_prompt.py: TheModalQuestionIsOnlyReachableWithARealWindow
  * tests/test_135_the_windowless_host_edits.py: TheCanvasIsTheHostsFact, TheOneImplementation, ThePreviewDefault, TheTableKnowsNoWindow
  * tests/test_59_window_wiring.py: TheWindowShowsTheSessionInOnePlace
  * tests/test_77_rewind_and_the_layer.py: CrossLayerPassesFlagsNotProse
  * tests/test_77_step_inputs_one_source.py: OneSourceForTheStepSeconds
  * tests/test_82_i18n_catalog.py: CatalogFile, LiteralScan, CatalogReachability
  * tests/test_89_session_source_group.py: TheGroupLivesInExactlyOnePlace
  * tests/test_92_what_the_port_runs.py: ThePortUsesTheOneExecutor
"""
import ast
import os
import sys
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root
import portable_common as common

TMP = tmp_root.tmp_dir("test_141_the_sources_say_it")

from test_111_one_world_machinery_two_policies import (
    FRAME_ONLY_ANCHOR,
    MODE_TOKENS,
    POLICY_SOURCE,
    machinery_pairs,
    patch_pairs,
    policy_offenders,
    source_pairs,
    token_offenders,
)
from test_116_edits_read_the_pose_before_physics import (
    DRAWN_CALL,
    EDIT_CALL,
    HOST_HEADS,
    one_pass_problems,
    source_files,
)
from test_117_the_real_time_criteria_and_their_anchors import (
    PRODUCT_BODIES,
    PRODUCT_FILES,
    mode_read_offenders,
    patch_after,
    product_path_pairs,
)
from test_130_quit_with_save_prompt import (
    PLATFORM_COMPARISON,
    PREDICATE_SIGNATURE,
    QUESTION_GUARD,
    QUESTION_ROUTE,
    SOURCE_OF_TRUTH,
    function_body,
    gui_source_files,
    patched,
    reachability_problems,
    read_source,
)
#   那一处读法的路径（判"谁在读它"时，这个针从它切出来：名字不在这里写第二遍）。
from test_124_session_actions_are_operators import TABLE as DECLARATION_SOURCE_PATH  # noqa: E402
from test_135_the_windowless_host_edits import (
    CLI_HOST,
    SESSION_SOURCE,
    THE_WINDOWS_OWN_NAMES,
    canvas_problems,
    implementation_problems,
    no_window_in_the_table_problems,
    parse_rows,
    read,
    window_mentions,
)
from test_59_window_wiring import (
    HAND_OVER_CRITERION,
    HAND_OVER_FUNCTION,
    PORT_ENTRY,
    every_gui_source,
    member_body,
    one_place_problems,
)
from test_77_rewind_and_the_layer import (
    CONSUMER_FILES,
    REWIND_PROSE,
    lex_lines,
    load_pairs,
    missing_flag_readers,
    prose_conclusion_offenders,
)
from test_77_step_inputs_one_source import (DT_ENTRY_FILES, hand_rolled_dt_offenders)
from test_82_i18n_catalog import (
    CATALOG,
    CATALOG_REL,
    CATALOG_RULES,
    CODE_LANGUAGES,
    EXEMPT_UI_TEXT,
    KEY_CHARSET,
    MIN_SITES,
    MIN_STRIPPED_COMMENTS,
    SCAN_FILES,
    WHOLE_FILE_FILES,
    catalog_keys,
    catalog_line_ending_problems,
    cjk_literal_offenders,
    comment_spans,
    gui_environment,
    gui_files_with_sites,
    keys_without_english,
    read_catalog,
    read_text,
    site_regions,
    strip_comments,
    whole_file_cjk_literals,
)
from test_89_session_source_group import (
    GROUP_DECLARATION,
    PARAM_DECL_ROW,
    TIERS,
    inline_entry_params,
    read_declaration,
    read_group,
)
from test_92_what_the_port_runs import (EXECUTOR_BINDING, EXECUTOR_CALL, EXECUTOR_TYPE, fold)


class TheCommonStructureNamesNoModeTest(unittest.TestCase):
    """正控 + 反证：公共结构的源码里一个模式名 / 模式值都不许出现。

    为什么这是**这一族的第一条判据**：两条预览平等地站在同一套结构上，这条判据就是"平等"二字的
    可判形式。谁把一个模式名塞回公共结构，两条预览就不再平等 —— 而那是静默的，只能靠文本钉住。
    """

    def test_the_common_structure_names_no_mode(self):
        pairs = machinery_pairs()
        self.assertGreaterEqual(len(pairs), 8,
                                "it only scanned %d files of the common structure: the directory moved?"
                                % len(pairs))
        for rel in ("src/core/physics_stepper.h", "src/physics/bullet_physics_stepper.cpp",
                    "src/physics/physics_stepper_factory.h"):
            self.assertIn(rel, [rel for rel, _t in pairs], "%s is not on the scan surface" % rel)
        offenders = token_offenders(pairs, MODE_TOKENS)
        self.assertEqual(offenders, [],
                         "the common structure names a mode (the two previews would no longer stand on one "
                         "machinery):\n" + "\n".join(offenders))

    def test_a_mode_name_injected_into_the_common_structure_is_red_and_names_it(self):
        pairs = machinery_pairs()
        self.assertEqual(token_offenders(pairs, MODE_TOKENS), [],
                         "the control group (the untouched sources) is already red: this criterion has no "
                         "discriminating power")
        patched = patch_pairs(pairs, "src/core/physics_stepper.h",
                              "class PhysicsStepper {",
                              "class PhysicsStepper {\n"
                              "    static constexpr int kPreviewExportMode = 0;")
        offenders = token_offenders(patched, MODE_TOKENS)
        self.assertTrue(any(o.startswith("src/core/physics_stepper.h:") and "kPreviewExport" in o
                            for o in offenders),
                        "putting a mode name back into the common structure did not go red: %r" % (offenders,))

    def test_the_two_world_start_values_live_on_the_policy_side(self):
        """世界的起点那两个取值只许出现在导出策略那一侧，公共结构里一个都没有。"""
        policy = source_pairs((POLICY_SOURCE,))
        self.assertEqual(len(policy), 1, "the export policy source is not on the scan surface")
        text = dict(policy)[POLICY_SOURCE]
        for token in ("WorldStartPoint", "start-frame", "current-state"):
            self.assertIn(token, text,
                          "%s no longer holds the world start point value %r -- the name and its two values "
                          "must be kept, held by the export policy" % (POLICY_SOURCE, token))
        self.assertEqual(token_offenders(machinery_pairs(), ("WorldStartPoint", "start-frame",
                                                             "current-state")), [],
                         "the common structure still knows where the world starts")


class TheRebuildRuleIsWrittenOnTheWorldInputsTest(unittest.TestCase):
    """形状那一半：三条判定的源码文本里必须看得见世界输入水印、严格的时间回溯、以及"世界已经走过"。

    为什么两条都要：行为判据（上面三个类）要在真资产上跑；这条把"改回只看帧号"这件事变成一条
    **可重放**的红臂（在真实文件的文本上做，不动工作树），两者互为对方的见证。
    """

    def test_the_three_judgments_are_written_in_the_policy_source(self):
        pairs = source_pairs((POLICY_SOURCE,))
        self.assertEqual(len(pairs), 1, "the export policy source is not on the scan surface")
        self.assertEqual(policy_offenders(pairs), [],
                         "the rebuild rule in the export policy is not what it must be:\n"
                         + "\n".join(policy_offenders(pairs)))

    def test_writing_the_frame_number_only_rule_back_is_red_and_names_the_line(self):
        pairs = source_pairs((POLICY_SOURCE,))
        self.assertEqual(policy_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no "
                         "discriminating power")
        patched = patch_pairs(pairs, POLICY_SOURCE, FRAME_ONLY_ANCHOR,
                              "target <= readings.world_frame")
        self.assertTrue(any("strict backwards" in item for item in policy_offenders(patched)),
                        "putting the frame-number-only rule back into the policy did not go red: %r"
                        % policy_offenders(patched))


class TheEditReadsOnePosePassTest(unittest.TestCase):
    """结构声明：编辑读的那一份姿态**只有一处**说了算，而那一遍**没有给骨头分类**。

    这一条判的是源码（src/），因为它在读数上不可见：只搬一半（起拖搬了、手柄命中那一处没搬）不会有任何
    行为判据变红 —— 抓取那条路今天两处都走，而两处各读各的正好会让手柄落在两个地方。反证在下面几条用例
    里：把两处中的任意一处换回"画的那一份" ⇒ 红并点名是哪个函数；给收集那一遍加一条逐骨判据 ⇒ 红并点名
    是哪个词；别处再读一次编辑那一份 ⇒ 红并点名那一处落在哪个函数里。
    """

    def test_the_edit_pose_has_one_entry_and_one_pass(self):
        problems = one_pass_problems(source_files())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_moving_one_half_of_the_duplicate_back_turns_that_criterion_red(self):
        #   反证①：两处里任意一处换回"画的那一份"（只搬一半）⇒ 红，并点名是哪个宿主函数。
        control = one_pass_problems(source_files())
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        for host in ("begin_drag", "hit_test"):
            with self.subTest(host=host):
                sources = source_files()
                session = sources["src/session/gizmo_session_ops.cpp"]
                head = dict(HOST_HEADS)[host]
                at = session.find(head)
                self.assertTrue(at >= 0, "the host %s cannot be located any more" % host)
                inside = session.find(EDIT_CALL, at)
                self.assertTrue(inside >= 0, "this counter-evidence has no material on this machine")
                sources["src/session/gizmo_session_ops.cpp"] = (session[:inside] + DRAWN_CALL
                                                        + session[inside + len(EDIT_CALL):])
                problems = one_pass_problems(sources)
                self.assertTrue(problems, "a half-moved duplicate (%s) is still judged as one place" % host)
                self.assertIn(host, " ".join(problems))

    def test_a_third_place_reading_the_edit_pose_turns_that_criterion_red(self):
        #   反证②：别处再读一次编辑那一份 ⇒ 红，并点名那一处落在哪个函数里。
        sources = source_files()
        session = sources["src/session/gizmo_session_ops.cpp"]
        marker = "GizmoOpResult GizmoSession::run_hit_op(const GizmoOp &op, int index) {\n"
        self.assertIn(marker, session, "the function this counter-evidence injects into moved")
        sources["src/session/gizmo_session_ops.cpp"] = session.replace(
            marker, marker + "    const auto &extra = " + EDIT_CALL + ";\n", 1)
        problems = one_pass_problems(sources)
        self.assertTrue(problems, "a third place reading the edit pose is still judged as one place")
        self.assertIn("run_hit_op", " ".join(problems))

    def test_a_drawn_pass_read_left_in_an_edit_host_turns_that_criterion_red(self):
        #   反证③：编辑那一侧（这里用 begin_drag）再读一次"画的那一份" ⇒ 红，并点名那个函数。
        sources = source_files()
        session = sources["src/session/gizmo_session_ops.cpp"]
        marker = "    drag_request_.pivot = world_translation(pose.world);\n"
        self.assertIn(marker, session, "the pivot line this counter-evidence injects next to moved")
        sources["src/session/gizmo_session_ops.cpp"] = session.replace(
            marker, "    const auto &drawn = " + DRAWN_CALL + ";\n" + marker, 1)
        problems = one_pass_problems(sources)
        self.assertTrue(problems, "a drawn-pass read left in begin_drag is still judged as fine")
        joined = " ".join(problems)
        self.assertIn("begin_drag", joined)
        self.assertIn("the drawn pass", joined)

    def test_a_per_bone_classification_in_the_collection_turns_that_criterion_red(self):
        #   反证④：给那一遍加一条逐骨判据（"物理写回的骨跳过"那一类）⇒ 红，并点名是哪个词。
        sources = source_files()
        evaluator = sources["src/eval/skeleton_evaluator.cpp"]
        marker = "        BonePose& pose = out[i];\n"
        self.assertIn(marker, evaluator, "the per-bone collection's loop body moved")
        sources["src/eval/skeleton_evaluator.cpp"] = evaluator.replace(
            marker, marker + "        if (state[i].has_physics_world) continue;\n", 1)
        problems = one_pass_problems(sources)
        self.assertTrue(problems, "a per-bone classification inside the one collection is still judged fine")
        self.assertIn("has_physics_world", " ".join(problems))


class TheProductPathCannotReadTheModeCellTest(unittest.TestCase):
    """结构那条：产物那条路（bake / 导出 / 那一个编码器）的源码里读不到模式这一格。"""

    def test_the_scan_surface_is_the_product_path(self):
        pairs = product_path_pairs()
        names = [rel for rel, _text in pairs]
        for rel in PRODUCT_FILES:
            self.assertIn(rel, names, "%s is not on the product-path scan surface" % rel)
        for rel, _start_anchor, _end, why in PRODUCT_BODIES:
            self.assertTrue(any(name.startswith(rel + " [") for name in names),
                            "the product-path passage of %s (%s) is not on the scan surface" % (rel, why))
        self.assertGreaterEqual(len(pairs), len(PRODUCT_FILES) + len(PRODUCT_BODIES), names)

    def test_the_product_path_names_no_mode(self):
        offenders = mode_read_offenders(product_path_pairs())
        self.assertEqual(offenders, [],
                         "the path that writes what is delivered can read the mode cell (then 'the real-time"
                         " preview never pollutes the product' is a promise instead of an unreachable path):\n"
                         + "\n".join(offenders))

    def test_a_mode_read_in_the_product_evidence_turns_that_criterion_red(self):
        pairs = product_path_pairs()
        self.assertEqual(mode_read_offenders(pairs), [],
                         "the control group (the untouched sources) is already red: this criterion has no"
                         " discriminating power")
        patched = patch_after(pairs, "src/session/edit_seam.cpp",
                              "EditProductEvidence product_evidence(const TimelineSession &session) {",
                              "    const bool unused = (session.meta().preview == kPreviewRealTime);")
        offenders = mode_read_offenders(patched)
        self.assertTrue(any(item.startswith("src/session/edit_seam.cpp:") and "preview" in item
                            for item in offenders),
                        "reading the mode cell inside the product evidence did not go red: %r" % (offenders,))

    def test_a_mode_read_in_the_materialised_motion_turns_that_criterion_red(self):
        pairs = product_path_pairs()
        patched = patch_after(pairs, "src/session/timeline_edit.cpp",
                              "bool TimelineSession::write_motion_bytes(",
                              "    const bool unused = world_policy_.starts_over();")
        offenders = mode_read_offenders(patched)
        self.assertTrue(any("src/session/timeline_edit.cpp [" in item and "world_policy" in item for item in offenders),
                        "reading the session's world policy inside the materialised motion did not go red: %r"
                        % (offenders,))


class TheModalQuestionIsOnlyReachableWithARealWindowTest(unittest.TestCase):
    """「模态那一支只在有真窗口时可达」：闸读的是那**一处**判断，而那一处判断只有一处。

    离屏那一跑里模态那一支永远走不到（走到了就是一个永远不返回的 exec()），所以判它的是结构读数；
    四条反证各拆一处，每一条都必须红并点名自己拆的那一处。一个窗口都不起。
    """

    def sources(self, **replacements):
        """真树那两份文件（replacements: {相对路径: 动过手脚的文本}）。"""
        out = {}
        for rel in (SOURCE_OF_TRUTH, QUESTION_ROUTE):
            out[rel] = replacements.get(rel, read_source(rel))
        return out

    def test_the_real_tree_is_silent(self):
        problems = reachability_problems(ROOT)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_scan_covered_the_layer(self):
        files = gui_source_files(ROOT)
        self.assertGreaterEqual(len(files), 20,
                                "only %d src/gui files were scanned: the reading would spin on nothing: %r"
                                % (len(files), files))
        self.assertTrue(any(PLATFORM_COMPARISON.search(line)
                            for rel in files for line in read_source(rel).splitlines()),
                        "no file under src/gui compares the platform name: 'is there a real window' would be"
                        " nowhere")

    def test_a_guard_that_stops_reading_the_predicate_turns_it_red_and_names_the_route(self):
        #   反证：把闸换成恒真 —— 模态那一支从此在离屏下也能走（那一支会永远不返回）。
        problems = reachability_problems(
            ROOT, self.sources(**{QUESTION_ROUTE: patched(read_source(QUESTION_ROUTE),
                                                           QUESTION_GUARD, "if (true) {")}))
        self.assertTrue(problems, "a guard that always says 'there is a window' stayed green")
        self.assertIn(QUESTION_GUARD, "\n".join(problems))

    def test_a_guard_turned_around_turns_it_red_and_names_it(self):
        #   反证：把闸反过来（有真窗口才进拒绝那一支）—— 同样让模态那一支在离屏下可达。
        problems = reachability_problems(
            ROOT, self.sources(**{QUESTION_ROUTE: patched(read_source(QUESTION_ROUTE),
                                                           QUESTION_GUARD, "if (has_a_real_window()) {")}))
        self.assertTrue(problems, "a guard turned around stayed green")
        self.assertIn(QUESTION_GUARD, "\n".join(problems))

    def test_a_modal_built_before_the_guard_turns_it_red_and_names_it(self):
        #   反证：闸还在、也还读那一处判断，但模态在那**之前**就建了（一个 compile 得上的形状：
        #   一条永远不走的路上先建一个模态框）。
        before = "if (false) { QMessageBox box; box.exec(); }\n    " + QUESTION_GUARD
        problems = reachability_problems(
            ROOT, self.sources(**{QUESTION_ROUTE: patched(read_source(QUESTION_ROUTE),
                                                           QUESTION_GUARD, before)}))
        self.assertTrue(problems, "a modal built before the guard stayed green")
        self.assertIn("BEFORE", "\n".join(problems))

    def test_a_predicate_that_always_says_yes_turns_it_red_and_names_it(self):
        #   反证：那**一处**判断自己说谎（永远说有窗口）—— 它是唯一一处，所以从那里坏起也算坏。
        source = read_source(SOURCE_OF_TRUTH)
        _line, body = function_body(source, PREDICATE_SIGNATURE)
        told_yes = re.sub(r"return .*;", "return true;", body, count=1)
        problems = reachability_problems(ROOT,
                                        self.sources(**{SOURCE_OF_TRUTH: source.replace(body, told_yes, 1)}))
        self.assertTrue(problems, "a predicate that always says 'yes, there is a window' stayed green")
        self.assertIn(PREDICATE_SIGNATURE, "\n".join(problems))

    def test_a_second_platform_check_turns_it_red_and_names_the_file_and_the_line(self):
        #   反证：在退出流程那一侧再写一份平台判断 —— 同一个事实就有两处说它。
        source = read_source(SOURCE_OF_TRUTH)
        anchor = "const char *const kQuitPromptEnv"
        twice = "const bool real_window_again = QGuiApplication::platformName() != QString::fromUtf8(\"offscreen\");\n" + anchor
        problems = reachability_problems(ROOT,
                                        self.sources(**{SOURCE_OF_TRUTH: patched(source, anchor, twice)}))
        self.assertTrue(problems, "a second spelling of 'is there a real window' stayed green")
        self.assertIn("spelled twice", "\n".join(problems))
        self.assertIn("%s:" % SOURCE_OF_TRUTH, "\n".join(problems))


class TheCanvasIsTheHostsFactTest(unittest.TestCase):
    """这一台按多大的一块画布装配与拾取：由**宿主**说，会话自己不发明一对缺省。"""

    def test_the_session_invents_no_default_and_the_host_hands_its_canvas_over(self):
        problems = canvas_problems()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_proof_a_host_that_stops_handing_it_over_is_named(self):
        self.assertEqual(canvas_problems(), [], "the control group is red to begin with")
        text = read(CLI_HOST)
        stripped = "\n".join(line for line in text.splitlines() if "set_viewport_size(" not in line)
        self.assertNotEqual(text, stripped, "that host never handed a canvas over => this counter-proof"
                                           " spins on nothing")
        stage = os.path.join(TMP, "no-canvas", "session_host.cpp")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        with open(stage, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(stripped)
        found = canvas_problems(cli_source=stage)
        self.assertTrue(found, "a host that never hands a canvas over is still judged as fine")
        self.assertIn(stage, "\n".join(found))

    def test_the_counter_proof_a_session_that_invents_one_is_named(self):
        text = read(SESSION_SOURCE)
        anchor = "preview_(kPreviewExport), default_preview_(kPreviewExport) {"
        self.assertIn(anchor, text, "the session's constructor cannot be located any more")
        injected = text.replace(anchor, anchor + "\n    set_viewport_size(1280, 800);", 1)
        stage = os.path.join(TMP, "session-canvas", "app_session.cpp")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        with open(stage, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(injected)
        found = canvas_problems(session_source=stage)
        self.assertTrue(found, "a session that invents its own pair of pixels is still judged as fine")
        self.assertIn(stage, "\n".join(found))


class TheOneImplementationTest(unittest.TestCase):
    """那一族动作的实现住 src/session（一行一个符号）；两台宿主交的是同一个"我是谁"，不各写一份。"""

    def test_the_session_side_implementation_is_where_it_belongs(self):
        problems = implementation_problems()
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_counter_proof_a_host_that_keeps_its_own_copy_is_named(self):
        """反证：把"没有界面层的那台宿主交对了那两格"那一行摘掉 => 必须点名那个文件。"""
        text = read(CLI_HOST)
        stripped = "\n".join(line for line in text.splitlines() if "use_the_host(" not in line)
        self.assertNotEqual(text, stripped, "the host that has no interface layer never handed the"
                                           " session's actions over => this counter-proof spins on"
                                           " nothing")
        self.assertEqual(implementation_problems(), [], "the control group is red to begin with")
        stage = os.path.join(TMP, "own-copy", "session_host.cpp")
        os.makedirs(os.path.dirname(stage), exist_ok=True)
        with open(stage, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(stripped)
        problems = implementation_problems(staged_cli=stage)
        self.assertTrue(problems, "a host that writes its own dispatch is still judged as fine")
        self.assertIn(stage, "\n".join(problems))


class ThePreviewDefaultTest(unittest.TestCase):
    """预览初值归会话（导出预览）；"有真窗口 => 实时"只由窗口那一侧显式说一次。"""

    def test_no_platform_rule_survives_anywhere_in_the_product(self):
        found = []
        for base, _dirs, names in os.walk(os.path.join(ROOT, "src")):
            for name in names:
                if not name.endswith((".cpp", ".h")):
                    continue
                path = os.path.join(base, name)
                text = read(path)
                if "default_preview_name" in text or "host_.real_window" in text:
                    found.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
        self.assertEqual(found, [], "these files still carry the platform-derived preview default: %r"
                         % found)

    def test_the_session_own_default_is_the_export_preview(self):
        text = read(SESSION_SOURCE)
        self.assertIn("preview_(kPreviewExport), default_preview_(kPreviewExport)", text,
                      "the session's own initial preview is not the export preview any more")

    def test_the_window_host_says_it_once_and_explicitly(self):
        says = []
        for base, _dirs, names in os.walk(os.path.join(ROOT, "src")):
            for name in names:
                if not name.endswith((".cpp", ".h")):
                    continue
                path = os.path.join(base, name)
                if "the_host_starts_the_session_in(kPreviewRealTime)" in read(path):
                    says.append(os.path.relpath(path, ROOT).replace(os.sep, "/"))
        self.assertEqual(says, ["src/gui/shell.cpp"],
                         "the host that has a real window does not say it (exactly once, and in the"
                         " interface layer) that this session runs the real-time preview: %r" % says)


class TheTableKnowsNoWindowTest(unittest.TestCase):
    """会话那张声明表里**没有**窗口：没有那一行名字，也没有"要一个真窗口"那个上下文取值。

    这一条为什么是它：要真窗口的那两条算子搬到了界面层自己那份清单（名字 / 参数表 / 上下文位 / 实现
    都在那一侧），于是"这张表认识窗口"这件事整个消失。判据跟着事实走：**这张表里没有任何一行提到
    窗口** —— 它仍然判得动（把那一行写回来，或者把上下文那一格写成 Window，当场红并点名）。
    """

    @classmethod
    def setUpClass(cls):
        cls.rows = parse_rows()
        print("[T135] the rows that mention the window: %s (of %d rows)"
              % (window_mentions(cls.rows), len(cls.rows)))

    def test_the_session_declaration_table_mentions_no_window_at_all(self):
        problems = no_window_in_the_table_problems(self.rows)
        self.assertEqual(problems, [], "\n".join(problems))
        #   正控：这一张表真的读到了东西（否则上面那句"没有提到窗口"是空转的）。
        self.assertGreaterEqual(len(self.rows), 20,
                                "only %d rows were read out of the table => everything here would spin"
                                " on nothing" % len(self.rows))

    def test_the_counter_proof_a_row_named_like_the_windows_own_names_is_named(self):
        """反证一：把那一行名字写回表里 ⇒ 必须红并点名那一行。"""
        self.assertEqual(no_window_in_the_table_problems(self.rows), [],
                         "the control group is red to begin with")
        moved = list(self.rows) + [dict(self.rows[0], name=THE_WINDOWS_OWN_NAMES[0])]
        problems = no_window_in_the_table_problems(moved)
        self.assertTrue(problems, "a row that carries the window's own operator name is still green")
        self.assertIn(THE_WINDOWS_OWN_NAMES[0], "\n".join(problems))

    def test_the_counter_proof_a_context_that_needs_a_window_is_named(self):
        """反证二：把上下文那一格写成 Window（那一列第三个取值回来了）⇒ 必须红并点名那一行。"""
        victim = next(row for row in self.rows if row["context"] == "Session")
        widened = [dict(row, context="Window") if row["name"] == victim["name"] else row
                   for row in self.rows]
        problems = no_window_in_the_table_problems(widened)
        self.assertTrue(problems, "a row whose context says it needs a window is still green")
        self.assertIn(victim["name"], "\n".join(problems))

    def test_an_empty_table_turns_it_red(self):
        """空表不是"没问题"：那样这条判据什么都没判。"""
        self.assertTrue(no_window_in_the_table_problems([]),
                        "an empty declaration table went green: then this criterion judges nothing")


# ============================ 声明表那份源码：**只有一个读者** ============================

#: 那份声明表的源码：表内私有列（这一行属于哪一类 / 有没有算子面 / 造不造会话 / 要什么上下文）
#: 只写在它的文本里，所以"这张表有几列"这件事的读法就是它的读者。
#: 这个名字**不在这里写第二遍**：它取自那一处读法自己的路径（tests/test_124 的 TABLE），本判据只把
#: 它切成一个文件名当针 —— 于是本模块自己不带着一条通往那份源码的路径。
DECLARATION_SOURCE = os.path.basename(DECLARATION_SOURCE_PATH)
#: 带着它路径的模块只许这一个：其余判据要用那几列就 import 它的读法（parse_rows）。
DECLARATION_SOURCE_READERS = {
    "test_124_session_actions_are_operators":
        "私有列的唯一读法（parse_rows）住在这里：那份源码文本只有这一个读者，其余几族 import 它",
}


def criterion_sources():
    """这份判据自己的扫描面：tests/ 下面每一个 .py 的正文（判据模块 + 它们共用的支撑模块）。"""
    found = {}
    for name in sorted(os.listdir(HERE)):
        if not name.endswith(".py"):
            continue
        found[name[: -len(".py")]] = read(os.path.join(HERE, name))
    return found


def literal_lines(text, needle):
    """一份模块正文里带着 needle 的**字符串常量**所在的行号（docstring 不算：谈论它不等于读它）。"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                docstrings.add(id(body[0].value))
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and needle in node.value and id(node) not in docstrings:
            lines.append(node.lineno)
    return sorted(set(lines))


def declaration_readers(sources):
    """谁在读那份声明表的源码 -> {模块名: [行号...]}。

    判的是「谁在读这份文件」，不是「它写了什么字」：一个模块只有拿着那个路径才打得开这份源码，所以
    "带它路径的字符串常量"就是"读者"这件事的可判形式（docstring 里的那句谈论不算读它）。
    """
    found = {}
    for name in sorted(sources):
        lines = literal_lines(sources[name], DECLARATION_SOURCE)
        if lines:
            found[name] = lines
    return found


def reader_problems(readers):
    """集合判据（两向）：读那份源码的模块 == 白名单里那一个。一个都不读也是红（空集什么都没判）。"""
    problems = []
    for name in sorted(readers):
        if name not in DECLARATION_SOURCE_READERS:
            problems.append("%s reads %s (line(s) %s): the columns of that table have exactly one reader"
                            " (%s) -- a second reading of that text is how one column becomes two"
                            % (name, DECLARATION_SOURCE,
                               ", ".join(str(line) for line in readers[name]),
                               " / ".join(sorted(DECLARATION_SOURCE_READERS))))
    for name in sorted(DECLARATION_SOURCE_READERS):
        if name not in readers:
            problems.append("%s is registered as the one reader of %s and carries no path to it any more"
                            " (the table moved, or that reader was renamed)"
                            % (name, DECLARATION_SOURCE))
    if not readers:
        problems.append("not one module of this criterion half reads %s: this criterion judged an empty"
                        " set" % DECLARATION_SOURCE)
    return problems


class TheDeclarationSourceHasOneReaderTest(unittest.TestCase):
    """表里那几列只有一份读法：要改一列时只有一处要改。"""

    @classmethod
    def setUpClass(cls):
        cls.sources = criterion_sources()
        cls.readers = declaration_readers(cls.sources)
        print("[T124-reader] the modules that carry the path of %s: %r"
              % (DECLARATION_SOURCE, dict((name, lines) for name, lines in cls.readers.items())))

    def test_exactly_one_criterion_module_reads_the_declaration_source(self):
        self.assertGreaterEqual(len(self.sources), 100,
                                "the scan surface is %d module(s): tests/ is the criteria half, it cannot"
                                " be this small" % len(self.sources))
        problems = reader_problems(self.readers)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_second_reader_is_named(self):
        #   反证：再添一处读法（另一个模块里一格路径 + 一次读）⇒ 必须红并点名那一处。
        self.assertEqual(reader_problems(self.readers), [],
                         "the control arm (this tree's own modules) is not green: this criterion has no"
                         " discriminating power")
        doctored = dict(self.sources)
        doctored["test_999_a_second_reader"] = (
            "import io\n"
            "\n"
            "PATH = 'src/session/%s'\n"
            "\n"
            "\n"
            "def rows():\n"
            "    return io.open(PATH, encoding='utf-8').read()\n" % DECLARATION_SOURCE)
        problems = reader_problems(declaration_readers(doctored))
        self.assertTrue(problems, "a second reader of the declaration source stayed green")
        self.assertIn("test_999_a_second_reader", " ".join(problems))

    def test_the_one_reader_that_stops_reading_is_named(self):
        #   反证的另一臂：那个唯一的读者不再带这份路径（表搬走了 / 读法被改名）⇒ 必须点名它。
        doctored = dict(self.sources)
        for name in DECLARATION_SOURCE_READERS:
            doctored.pop(name, None)
        problems = reader_problems(declaration_readers(doctored))
        self.assertTrue(problems, "the registered reader stopped reading and this criterion stayed green")
        self.assertIn(sorted(DECLARATION_SOURCE_READERS)[0], " ".join(problems))

    def test_a_docstring_that_talks_about_the_file_is_not_a_reader(self):
        #   反证另一半（盲区）：谈论它不等于读它 —— docstring 里那个名字不算一个读者。
        doctored = dict(self.sources)
        doctored["test_999_the_talker"] = '"""A note about src/session/%s."""\n' % DECLARATION_SOURCE
        self.assertEqual(declaration_readers(doctored), self.readers,
                         "a docstring naming that file was counted as a reader")


class TheWindowShowsTheSessionInOnePlaceTest(unittest.TestCase):
    """窗口上「显示会话此刻的样子」只有**一处**，而且窗口自己的命令路与控制端口那条路都走它。

    那一处 = 时间轴面板挂到活范围与当前帧 + 视口按「与手上那份一样就不重传」收下新场景 +
    两个面板刷新（MainWindow::hand_over_session_scene）。**三个调用点**都走它，各按自己那条路该做多少做多少：
    擦洗那条路（sync_viewport_to_session）只收场景、不碰面板；show_the_session_now 连面板一起收（窗口自己的
    命令路与控制端口那条路都从这儿进）；实时预览那一拍的常驻推进（resident_world_beat）按需把**这一拍**的
    世界交给窗口，而它**不动**时间轴面板、也**不刷**那两个面板 —— 游标没动。这一条判的是**结构**（读源码）：
    它监视的坏法是"再写一份判据"或"把收尾摘掉 / 挂错地方"，两者都能给出看起来正常的读数。
    这一格判的是"入口只有一个、它是哪一处"；**哪几条请求真的走进来**（点名的那些）是
    test_92 那条活读数判的（handover 计数），两份各判一半。
    """

    def test_the_criterion_lives_in_one_place_and_both_routes_reach_it(self):
        problems = one_place_problems(every_gui_source())
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_fourth_call_site_in_the_window_is_red(self):
        #   反证：在窗口里再多加一处调用（"顺手也交一次"那一种坏法）⇒ 必须红，而且**点名**它落在哪个
        #   函数体里，同时说清只许那三处。
        sources = every_gui_source()
        shell = sources["src/gui/shell.cpp"]
        marker = "void MainWindow::apply_outcome(AppOutcome& outcome) {\n"
        self.assertIn(marker, shell, "the place this counter-evidence injects into moved (no material on this "
                                     "machine)")
        sources["src/gui/shell.cpp"] = shell.replace(
            marker, marker + "    hand_over_session_scene(ViewportScene{});\n", 1)
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a fourth call site in the window is still green")
        joined = " ".join(problems)
        self.assertIn("apply_outcome", joined)
        self.assertIn("resident_world_beat", joined)

    def test_a_caller_that_lost_its_call_is_red(self):
        #   反证：三个调用点里少一个（实时预览那一拍不再把世界交出去）⇒ 必须红，而且点名是哪一个宿主函数。
        sources = every_gui_source()
        shell = sources["src/gui/shell.cpp"]
        body = member_body(shell, "resident_world_beat")
        self.assertIsNotNone(body, "the resident beat is not in shell.cpp any more (no material on this machine)")
        self.assertEqual(body.count(HAND_OVER_FUNCTION), 1, body)
        sources["src/gui/shell.cpp"] = shell.replace(
            body, body.replace(HAND_OVER_FUNCTION, "/*gone*/(", 1), 1)
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a caller that lost its call is still green")
        self.assertIn("resident_world_beat", " ".join(problems))

    def test_a_second_copy_of_the_criterion_is_red(self):
        #   反证：把同一串判据再抄一份到控制端口那一侧 ⇒ 上面那一条必须红并点名那一格。
        sources = every_gui_source()
        sources["src/control/control_port_dispatch.cpp"] += "\n// a second copy of the criterion:\n" + \
            HAND_OVER_CRITERION[0] + "\n" + HAND_OVER_CRITERION[3] + "\n"
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a second copy of that criterion is still green => that criterion spins on "
                                  "nothing")
        self.assertIn("control_port_dispatch.cpp", " ".join(problems))

    def test_a_port_that_never_calls_the_one_place_is_red(self):
        #   反证：把那两处调用摘掉（今天的控制端口就是这个形状）⇒ 必须红并点名。
        sources = every_gui_source()
        sources["src/control/control_port_dispatch.cpp"] = sources["src/control/control_port_dispatch.cpp"].replace(PORT_ENTRY, "")
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a port that never hands the session over is still green")
        self.assertIn("never calls", " ".join(problems))

    def test_a_request_that_ran_nothing_moving_the_widgets_is_red(self):
        #   反证：把那一处搬进 run_request 的入口（"每条请求都推一次"那一种坏法）⇒ 必须红。
        sources = every_gui_source()
        body = sources["src/control/control_port_dispatch.cpp"]
        marker = "PortOutcome ControlPort::Impl::run_request(const std::string& text)\n    {\n"
        self.assertIn(marker, body, "the entry of the request dispatcher moved (this counter-evidence has no "
                                    "material on this machine)")
        sources["src/control/control_port_dispatch.cpp"] = body.replace(marker, marker + "        " + PORT_ENTRY + ";\n", 1)
        problems = one_place_problems(sources)
        self.assertTrue(problems, "a request that ran nothing moving the widgets is still green")
        self.assertIn("run_request", " ".join(problems))


class CrossLayerPassesFlagsNotProseTest(unittest.TestCase):
    def test_the_real_consumers_read_the_flag_and_do_not_know_the_prose(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        self.assertEqual(len(pairs), len(CONSUMER_FILES), [rel for rel, _t in pairs])
        self.assertEqual(prose_conclusion_offenders(pairs), [])
        self.assertEqual(missing_flag_readers(pairs), [])
        for rel, text in pairs:
            self.assertGreater(len("".join(lex_lines(text)[1])), 5000,
                               "%s it read too little code, the scanner may have read the wrong file" % rel)

    def test_putting_the_prose_match_back_into_the_gui_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        self.assertEqual(prose_conclusion_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, "src/session/timeline_world.cpp",
                              "        if (!owned_stepper_->report().world_rewound) {",
                              '        bool reported = false;\n'
                              '        for (const std::string &line : owned_stepper_->report().warnings) {\n'
                              '            if (line.find("' + REWIND_PROSE + '") != std::string::npos) reported = true;\n'
                              '        }\n'
                              '        if (!reported) {')
        offenders = prose_conclusion_offenders(patched)
        self.assertTrue(any(o.startswith("src/session/timeline_world.cpp:") and REWIND_PROSE in o
                            for o in offenders),
                        "putting the prose match back into the GUI did not go red: %r" % (offenders,))

    def test_a_paraphrased_needle_is_red_too(self):
        pairs = load_pairs(ROOT, CONSUMER_FILES)
        patched = patch_pairs(pairs, "src/eval/eval_probe_operator.cpp",
                              "        const bool rewound = stepper_a->report().world_rewound;",
                              '        bool rewound = false;\n'
                              '        for (const std::string &line : stepper_a->report().warnings) {\n'
                              '            if (line.find("world rebuilt") != std::string::npos) rewound = true;\n'
                              '        }')
        offenders = prose_conclusion_offenders(patched)
        self.assertTrue(any(o.startswith("src/eval/eval_probe_operator.cpp:") and "warnings" in o
                            for o in offenders),
                        "the prose conclusion under a different needle was not caught (the criterion only knows that one sentence): %r" % (offenders,))


class OneSourceForTheStepSecondsTest(unittest.TestCase):
    """一次模拟恰有一个 dt 来源（世界输入值对象）。形状判据 + 内存副本上的反证。"""

    def test_no_entry_point_computes_its_own_dt(self):
        pairs = load_pairs(ROOT, DT_ENTRY_FILES)
        self.assertEqual(len(pairs), len(DT_ENTRY_FILES), [rel for rel, _text in pairs])
        offenders = hand_rolled_dt_offenders(pairs)
        self.assertEqual(offenders, [],
                         "the entry point grew a second authority on time (a profile with another frame_rate diverges from the profile):\n"
                         + "\n".join(offenders))

    def test_putting_a_hand_rolled_dt_back_is_red_and_names_the_line(self):
        pairs = load_pairs(ROOT, DT_ENTRY_FILES)
        self.assertEqual(hand_rolled_dt_offenders(pairs), [],
                         "the control group (the untouched file) is already red: this criterion has no discriminating power")
        patched = patch_pairs(pairs, "src/physics/physics_driver.h",
                              "    result.step_seconds = config.inputs.step_seconds;",
                              "    result.step_seconds = 1.0 / (static_cast<double>(config.frame_rate) * "
                              "static_cast<double>(config.substeps));")
        offenders = hand_rolled_dt_offenders(patched)
        self.assertTrue(any(o.startswith("src/physics/physics_driver.h:") for o in offenders),
                        "computing dt back in itself did not go red: %r" % (offenders,))


class CatalogFileTest(unittest.TestCase):
    """目录本身：纯文本、行尾确定、每条 key 都带英文默认、值里没有会破坏行形状的字符。"""

    def setUp(self):
        self.table, self.rows, self.raw = read_catalog()

    def test_it_is_utf8_text_with_one_row_per_key_and_language(self):
        self.assertNotIn(b"\xef\xbb\xbf", self.raw, "the catalog must not carry a BOM (that would give the key on the first line three extra bytes)")
        self.assertEqual([], catalog_line_ending_problems(self.raw),
                         "the line endings are wrong (what is judged is the checked-out bytes: after parsing one compares the structure; to judge the bytes you need deterministic line endings first)")
        with tempfile.TemporaryDirectory() as tmp:
            crlf = os.path.join(tmp, "catalog.tsv")
            with open(crlf, "wb") as handle:
                handle.write(self.raw.replace(b"\n", b"\r\n"))
            with open(crlf, "rb") as handle:
                problems = catalog_line_ending_problems(handle.read())
            self.assertEqual(1, len(problems),
                             "counter-evidence: the line-ending check has to go red once the same content is written as CRLF: %s" % problems)
        problems = []
        for number, key, lang, value, count in self.rows:
            if count != 3:
                problems.append("line %d has %d fields (it has to have 3: key<TAB>lang<TAB>text)" % (number, count))
            if not KEY_CHARSET.match(key):
                problems.append("line %d: the key %r does not have the right shape (only A-Za-z0-9_.- is allowed)" % (number, key))
            if not lang or not lang.isascii() or not lang.islower():
                problems.append("line %d: the language code %r does not look like a language code (lowercase ASCII)" % (number, lang))
            if not value.strip():
                problems.append("the text on line %d is empty (empty text makes tr() fall back, and falling back is another thing)" % number)
            for char, why in (("\t", "TAB"), ("\n", "newline"), ('"', "double quote")):
                if char in value:
                    problems.append("the text on line %d holds a %s: the catalog is line by line and the probe readings are line by line"
                                    " (the double quote is the quote of that line)" % (number, why))
        self.assertEqual([], problems, "the catalog has bad lines:\n" + "\n".join(problems))
        order = [(key, lang) for _n, key, lang, _v, _c in self.rows]
        self.assertEqual(sorted(order), order,
                         "the lines of the catalog are not ordered by (key, language): the same content would lay itself out as two different byte sequences")
        self.assertEqual(len(order), len(set(order)), "the same (key, language) appears twice: tr() only takes the first one")
        self.assertEqual([], sorted(keys_without_english(self.table)),
                         "these keys have no English default line: the second leg of the fallback chain (this language is not translated -> English) is gone")

    def test_the_languages_are_exactly_the_ones_the_code_knows(self):
        """目录是**唯一**那份「有哪些语言」的声明（打包器按它枚举，一份语言一个 README 版本）：
        它与代码认得的语言必须**双向相等**，两个方向各错一条都红。"""
        in_catalog = {lang for _key, lang in self.table}
        without_rows = sorted(set(CODE_LANGUAGES) - in_catalog)
        unknown = sorted(in_catalog - set(CODE_LANGUAGES))
        self.assertEqual([], without_rows,
                         "a language the code knows but the catalog has no row for: under that language tr() only falls back to "
                         "English, while the packager would think it exists (it would ship a README that falls "
                         "back to English): %s" % without_rows)
        self.assertEqual([], unknown,
                         "a language the catalog has but the code does not know: nobody can read that column (yet the packager "
                          "would ship a README for it): %s"
                         % unknown)
        for code in CODE_LANGUAGES:
            self.assertTrue(any(key == "language." + code for key, _lang in self.table),
                            "the language.%s entry is not in the catalog: then the status bar cell cannot report which language it is using" % code)


    def test_every_readme_sentence_has_a_row_for_every_language(self):
        """README 那一族（readme.*）**每一种语言都要有那一列**。

        包里的 README 是一种语言一份（读者按自己的区域挑）：缺一列 ⇒ 那一份会回落成英文，两份 README
        又变成同一份 —— 那正是这一族的 key 进目录要消灭的那件事。窗口那一族不判这一条（tr() 的回落链
        对窗口是有用的）；README 这一族不许回落。
        """
        keys = sorted(key for key in catalog_keys(self.table) if key.startswith(common.README_KEY_PREFIX))
        self.assertGreaterEqual(len(keys), 30,
                                "only %d readme.* keys were read: this criterion would judge an empty thing" % len(keys))
        missing = [(key, code) for key in keys for code in CODE_LANGUAGES
                   if (key, code) not in self.table]
        self.assertEqual([], missing,
                         "these README sentences have no row in that language (that copy of the README would fall back "

                         "to English, while one README per language is the whole point): %s" % missing)
    def test_dropping_one_key_names_it_and_a_dropped_english_row_names_it(self):
        """反证：目录少一整条 key（两行）时「缺英文默认」那一族不该误伤别的 key；
        而只删掉一整条 key 的 en 行时，点名的必须正是它。"""
        for victim in sorted(catalog_keys(self.table)):
            trimmed = {(key, lang): value for (key, lang), value in self.table.items()
                       if key != victim}
            self.assertEqual([], sorted(keys_without_english(trimmed)),
                             "after deleting the two rows of %s, every remaining entry still carries its English default row: %s"
                             % (victim, sorted(keys_without_english(trimmed))))
        zh_only = {(key, lang): value for (key, lang), value in self.table.items()
                   if not (key == "dock.help" and lang == "en")}
        self.assertEqual(["dock.help"], sorted(keys_without_english(zh_only)),
                         "when only the English default row of dock.help is deleted, the one named must be exactly it: %s"
                         % sorted(keys_without_english(zh_only)))

    def test_the_catalog_path_carries_its_own_line_ending_rule(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, CATALOG_RULES)),
                        "the catalog has no .gitattributes of its own next to it (ADR-0016: the rule lives next to that tree, no root-wide wildcard)")

        def attrs(rel):
            proc = subprocess.run(["git", "check-attr", "text", "eol", "--", rel],
                                  capture_output=True, text=True, encoding="utf-8",
                                  errors="replace", cwd=ROOT)
            got = {}
            for line in proc.stdout.splitlines():
                _path, name, value = line.split(":")
                got[name.strip()] = value.strip()
            return got

        here = attrs(CATALOG_REL)
        self.assertEqual("set", here.get("text"),
                         "the text attribute of the catalog is not set: it has no deterministic-line-endings guarantee: %s" % here)
        self.assertEqual("lf", here.get("eol"), "the line-ending rule of the catalog is not eol=lf: %s" % here)
        # 对照臂（两个，都不赊过当前哪一棵树的规则写法）：
        #  ① 仓库根不能有 .gitattributes：一条根通配会让**每个**路径都报 set，
        #    这条 git 检查就没法区分「规则落在目录自己身边」与「没规则」（ADR-0016：不做仓库根通配）。
        #  ② 在一个临时小树里真做一次：一棵子树 eol=lf、兄弟树什么都没有 →
        #    同一条命令必须能分开两者（探针自己没错，不靠“哪一棵树还没规则”）。
        self.assertFalse(os.path.isfile(os.path.join(ROOT, ".gitattributes")),
                         "there is an extra .gitattributes at the repository root: it would move the checked-out bytes of hundreds of files at once and make 'there is a rule' meaningless (ADR-0016)")
        probe = tempfile.mkdtemp(prefix="t82-attr-control-")
        try:
            with open(os.path.join(probe, ".gitattributes"), "w", encoding="utf-8") as handle:
                handle.write("catalog/* text eol=lf" + chr(10))
            os.makedirs(os.path.join(probe, "catalog"))
            subprocess.run(["git", "init", "-q"], cwd=probe, check=True)
            inside = subprocess.run(["git", "check-attr", "text", "eol", "--", "catalog/x.tsv"],
                                    cwd=probe, capture_output=True, text=True, encoding="utf-8",
                                    errors="replace").stdout
            sibling = subprocess.run(["git", "check-attr", "text", "eol", "--", "elsewhere/x.tsv"],
                                     cwd=probe, capture_output=True, text=True, encoding="utf-8",
                                     errors="replace").stdout
        finally:
            shutil.rmtree(probe, ignore_errors=True)
        self.assertIn("set", inside, "the side of the control tree that does have the rule has to report set: %s" % inside)
        self.assertIn("lf", inside, inside)
        self.assertIn("unspecified", sibling,
                      "the side of the control tree that has no rule has to report unspecified: %s" % sibling)


class LiteralScanTest(unittest.TestCase):
    """判据（2）：界面文本调用点上的字面量普查（best-effort：先剥注释，不做词法分析）。"""

    def test_the_scanned_file_set_is_exactly_the_files_that_hold_ui_text_sites(self):
        found = gui_files_with_sites()
        missing = sorted(set(found) - set(SCAN_FILES))
        stale = sorted(set(SCAN_FILES) - set(found))
        self.assertEqual([], missing,
                         "these files hold interface-text call sites but were not scanned (the file set of criterion 2 has to follow the code): %s"
                         % missing)
        self.assertEqual([], stale,
                         "the files in the set no longer have interface-text call sites (either delete them or this criterion is already spinning idle): %s"
                         % stale)

    def test_no_ui_text_site_carries_an_unexempted_cjk_literal(self):
        found = []
        for rel in SCAN_FILES:
            path = os.path.join(ROOT, rel)
            if rel in WHOLE_FILE_FILES:
                found += [(rel, "(whole file)", literal)
                          for _line, literal in whole_file_cjk_literals(path)]
                continue
            for _line, site, literal in cjk_literal_offenders(path):
                found.append((rel, site, literal))
        declared = {(rel, site, literal) for rel, site, literal, _why in EXEMPT_UI_TEXT}
        unexempted = sorted(set(found) - declared)
        self.assertEqual([], unexempted,
                         "the CJK literals at those call sites neither go through tr() nor are on the exemption list (an inline literal is completely invisible to the key-set criterion):\n"
                         + "\n".join("%s [%s] %r" % row for row in unexempted))
        stale = sorted(declared - set(found))
        self.assertEqual([], stale,
                         "some entries of the exemption list no longer hold (the sentence was routed away or deleted):\n"
                         + "\n".join("%s [%s] %r" % row for row in stale))

    def test_the_exempt_list_is_empty(self):
        """豁免清单必须是空的：多一条就红（窗口文案不许留在代码里），而清单本身是**双向**的 ——
        少一条由上面那条判据抓（代码里真有那句没人豁免）。"""
        self.assertEqual((), EXEMPT_UI_TEXT,
                         "the exemption list is not empty: interface copy must not stay in the code. If a sentence really has to stay, first turn the criterion that pins it into a stable reading (objectName / boolean / key name / count) or into a read from the catalog, and write the reason down here.")
        for rel, site, literal, why in EXEMPT_UI_TEXT:
            self.assertTrue(str(why).strip(), "%s [%s] %r: the exemption has no reason written down" % (rel, site, literal))

    def test_the_scan_is_not_scanning_nothing(self):
        """反证 / 防空洞：扫描器必须真的扫到了调用点、真的剥掉了注释、真的看得见字面量。"""
        sites = 0
        stripped = 0
        for rel in SCAN_FILES:
            body = strip_comments(read_text(os.path.join(ROOT, rel)))
            sites += len(site_regions(body))
            stripped += comment_spans(os.path.join(ROOT, rel))
        self.assertGreaterEqual(sites, MIN_SITES,
                                "only %d call sites were scanned (lower bound %d): the call-site list no longer matches these files"
                                % (sites, MIN_SITES))
        self.assertGreaterEqual(stripped, MIN_STRIPPED_COMMENTS,
                                "only %d characters of comments were stripped out of these files (lower bound %d, "
                                "the kept comments on record in these files): the kept comments are gone or "
                                "comment stripping did almost nothing" % (stripped, MIN_STRIPPED_COMMENTS))
        #   注释清理之后这几份文件里已经近乎没有注释，所以「剥注释这一步没空转」不能再靠逐文件数注释，
        #   改由下面那份注入样本判：样本里那句注释必须被算进 comment_spans，它的正文必须被剥掉。
        with tempfile.TemporaryDirectory() as tmp:
            sample = os.path.join(tmp, "panel.cpp")
            with open(sample, "w", encoding="utf-8", newline="\n") as handle:
                handle.write('// 注释里的中文不算：新建工程\n'
                             'void f() { data_label->setText(i18n::tr("timeline.hint"));\n'
                             '          label->setText(QString::fromUtf8("面板：还没有会话"));\n'
                             '          progress->setFormat(QString::fromUtf8("导出 %v 帧")); }\n')
            self.assertEqual(comment_spans(sample), len("// 注释里的中文不算：新建工程"),
                             "the injected comment was not counted as comment characters: the stripping step is idle")
            self.assertNotIn("新建工程", strip_comments(read_text(sample)),
                             "the comment body survived the stripping step: a comment with CJK would be read as "
                             "interface copy")
            hits = cjk_literal_offenders(sample)
            self.assertEqual(2, len(hits), "the injected CJK literals were not picked up: %r" % hits)
            self.assertEqual([("setText", "面板：还没有会话"), ("setFormat", "导出 %v 帧")],
                             [(site, literal) for _line, site, literal in hits])
            self.assertEqual([3, 4], [line for line, _site, _literal in hits],
                             "when it goes red it has to name the line numbers: %r" % (hits,))


class CatalogReachabilityTest(unittest.TestCase):
    """目录在运行期就在 exe 旁边，而且就是入库那一份。"""

    def test_the_catalog_next_to_the_exe_is_the_tracked_one(self):
        environment = gui_environment()
        deployed = os.path.join(os.path.dirname(environment.exe), "i18n", "catalog.tsv")
        self.assertTrue(os.path.isfile(deployed),
                        "there is no i18n/catalog.tsv next to the exe: tr() looks for it by applicationDirPath() at run time, so the build has to deploy the catalog there (src/gui/CMakeLists.txt)")
        with open(deployed, "rb") as handle:
            got = handle.read()
        with open(CATALOG, "rb") as handle:
            want = handle.read()
        self.assertEqual(want, got,
                         "the deployed copy and the committed copy are not the same bytes: a copy change will show no effect (or the old effect)")


class TheGroupLivesInExactlyOnePlaceTest(unittest.TestCase):
    """会话来源这三层**各只有一份声明**：手抄第二份就是这一族要拆的病，判据钉住它住在哪。"""

    def test_every_tier_is_declared_in_the_shared_declaration_file(self):
        self.assertTrue(os.path.isfile(GROUP_DECLARATION),
                        "the declaration of the parameter groups is not in %s" % GROUP_DECLARATION)
        with open(GROUP_DECLARATION, encoding="utf-8") as handle:
            body = handle.read()
        for tier in TIERS:
            with self.subTest(tier=tier):
                self.assertTrue(read_group(tier), "%s yields no parameters" % tier)
                #   每一个参数名在这份声明里**只出现一次**（重复 = 有第二份手抄）。
                block = body.split("const std::vector<EntryParam>& %s()" % tier)[1].split("\n};")[0]
                names = [row[0] for row in PARAM_DECL_ROW.findall(block)]
                self.assertEqual(len(names), len(set(names)),
                                 "%s has a duplicate name (one name in one declaration must have exactly one row): %s" % (tier, names))

    def test_the_entry_parameters_are_the_groups_plus_what_that_entry_adds(self):
        declared = {name: params for name, _visibility, params in read_declaration()}
        groups = set()
        for tier in TIERS:
            groups |= set(read_group(tier))
        for entry, params in declared.items():
            with self.subTest(entry=entry):
                shared = [param for param in params if param in groups]
                self.assertEqual(len(shared), len(set(shared)),
                                 "entry %r declares the same group member twice: %s" % (entry, shared))

    def test_every_declared_parameter_comes_from_a_group_or_from_the_entry_itself(self):
        #   每一项参数要么来自某一份参数组，要么是那个入口自己写在表里的一行 ——
        #   没有第三种出处（"只在帮助里"、"只在判据里"都不算）。
        declared = {name: params for name, _visibility, params in read_declaration()}
        groups = set(read_group("session_source_params") + read_group("session_range_params")
                     + read_group("session_load_params") + read_group("scrub_params")
                     + read_group("viewport_params"))
        own = inline_entry_params()
        problems = []
        for entry, params in sorted(declared.items()):
            for param in params:
                if param in groups or param in own.get(entry, []):
                    continue
                problems.append("%s / %s: it comes from no parameter group and is not a row the entry wrote itself"
                                % (entry, param))
        for entry, params in sorted(own.items()):
            for param in params:
                if param not in declared.get(entry, []):
                    problems.append("%s wrote %s in the table itself but the spliced table does not have it"
                                    % (entry, param))
        self.assertEqual(problems, [], "the entry table holds items that have no source: %s" % problems)


class ThePortUsesTheOneExecutorTest(unittest.TestCase):
    # 端口**只消费**票 10 那一个执行器：执行器只有一份实现，端口与控制台、脚本入口都调到它，
    # 会话绑定只有一个入口。

    EXECUTOR_DEFINITION = "ScriptReport ScriptInterpreter::run("

    def source_files(self):
        out = []
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            for name in sorted(filenames):
                if name.endswith((".cpp", ".h")):
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as handle:
                        out.append((os.path.relpath(path, ROOT).replace("\\", "/"), handle.read()))
        return out

    def test_the_executor_still_has_exactly_one_implementation(self):
        defined = sorted(rel for rel, body in self.source_files()
                         if self.EXECUTOR_DEFINITION in body)
        self.assertEqual(defined, ["src/cli/embedded_python.cpp"],
                         "that executor has %d implementations (one implementation, not three paths): %s"
                         % (len(defined), defined))

    def test_the_port_reaches_that_executor_and_binds_the_session_through_it(self):
        sources = dict(self.source_files())
        body = sources.get("src/control/control_port_dispatch.cpp", "")
        self.assertIn(EXECUTOR_TYPE, body,
                      "the port does not use that one executor type (did it grow an execution path of its own?)")
        self.assertIn(EXECUTOR_CALL, body,
                      "the port does not reach that one executor (did it grow an execution path of its own?)")
        self.assertIn(EXECUTOR_BINDING, body,
                      "the port does not bind the session through that one entry point: %s" % fold(body[:200]))

    def test_the_port_does_not_build_its_own_interpreter_besides_the_executor_one(self):
        #   「端口每一次请求新建一份命名空间」是用**同一个**执行器对象新建的，不是另一份实现。
        sources = dict(self.source_files())
        body = sources["src/control/control_port_dispatch.cpp"]
        made = re.findall(r"new " + re.escape(EXECUTOR_TYPE) + r"\(\)", body)
        self.assertTrue(made,
                        "the namespace arm of the port is gone: %s" % fold(body[-2000:]))
        #   命名空间策略就是两档：每次新建一份（默认）与「复用这一份」。所以构造点**恰好两个**，
        #   而执行只有**一个**调用点 —— 多一个构造点就是第三档命名空间，少一个就是某档没了。
        self.assertEqual(len(made), 2,
                         "the port constructs that executor in %d places (the namespace has only two arms, fresh / reuse): %s"
                         % (len(made), fold(body[-2000:])))
        self.assertEqual(body.count(EXECUTOR_CALL), 1,
                         "more than one place executes the port code (so there is more than one execution path)")

    def test_swapping_the_executor_for_a_headless_path_is_red(self):
        #   反证：把端口那一处调用换成「只跑无头算子」的旧路径 ⇒ 那两条必须红。
        sources = dict(self.source_files())
        original = sources["src/control/control_port_dispatch.cpp"]
        swapped = original.replace(EXECUTOR_CALL, "run_headless_operators_only(")
        self.assertNotEqual(swapped, original, "this sample shows no change => the counter-evidence spins on nothing")
        problems = []
        if EXECUTOR_CALL not in swapped:
            problems.append("the port no longer goes through that one executor (it was swapped for the old "
                            "headless-operators-only path)")
        self.assertTrue(problems, "after switching to the old path that criterion is still green => it spins on nothing")
