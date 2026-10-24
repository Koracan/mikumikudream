#!/usr/bin/env python3
"""结构视图与属性面板。

原来两条判「action ledger 只搬了一格 / export ticket 05 已经做完」，是一次性验收；
面板与动作的真实读数由本模块的 panel/action 一族判，action 集合与菜单接线由 test_59 判。
重新立 ticket 账的条件：迁移票面重放，不进测试。

票 05 削过：原来这里钉的是2 条英文句子断言（例如「size + visibility checked on 8 of them」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 08）：删掉的六条 —— 三处"探针是绿的"（前提）、声明/拒绝/面板三份名单那一类的两个前置（未知名字真被那一行拒了、三份读数非空）、以及 smoke 控件契约（test_60 留着同一条）。重新立前置的条件：它变成产品自报的一格读数。"""
# WINDOW-MODULE: 本模块起窗口进程，所以它在 tests/run_all.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算。
import json
import math
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _extra in (HERE, TOOLS):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402
from account_declaration_support import accounting_line_problems, declared_a_reading  # noqa: E402
import gui_entries_support as gui_entries  # noqa: E402
from api_json_support import entry_page_text  # noqa: E402
import window_batch  # noqa: E402

import tmp_root

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_BONES = 4
BONE_PIVOT = 1
BONE_TIP = 3
FIXTURE_END = 40

TMP = tmp_root.tmp_dir("t61-structure-view-and-properties")
VIEWPORT_SIZE = re.compile(r"mmdm_viewport \[[^\]]*\]: visible=1 size=(?P<width>\d+)x(?P<height>\d+)$")
_PIXEL_CACHE = {}


def derived_viewport_pixels():
    if "value" in _PIXEL_CACHE:
        return _PIXEL_CACHE["value"]
    smoke = run_raw("--smoke-test")
    size = None
    for line in smoke.stdout.splitlines():
        match = VIEWPORT_SIZE.search(line.strip())
        if match:
            size = (int(match.group("width")), int(match.group("height")))
            break
    if size is None:
        raise AssertionError("the --smoke-test output has no size line for mmdm_viewport:\n%s" % text_of(smoke))
    width, height = size
    if not os.path.isdir(TMP):
        os.makedirs(TMP)
    dump = os.path.join(TMP, "pick-pixels-%dx%d.json" % (width, height))
    proc = run_cli("gizmo_dump", "--output", dump, "--model", FIXTURE_MODEL,
                   "--motion", FIXTURE_MOTION,
                   "--viewport-size", "%dx%d" % (width, height),
                   "--op", "select:%d" % BONE_PIVOT, "--op", "hit:translate:0,0")
    if proc.returncode != 0:
        raise AssertionError("gizmo_dump went red (cannot get the handle geometry of that bone):\n%s" % text_of(proc))
    with open(dump, encoding="utf-8") as handle:
        data = json.load(handle)
    hit = data["results"][1]["handle_hit"]
    handle_y = None
    for candidate in hit["candidates"]:
        if candidate["name"] == "translate_y":
            handle_y = candidate
    if handle_y is None:
        raise AssertionError("handle_hit has no translate_y: %r" % hit["candidates"])
    ax, ay = handle_y["screen_a"]
    bx, by = handle_y["screen_b"]
    length = math.hypot(bx - ax, by - ay)
    if length <= 0.0:
        raise AssertionError("the on-screen segment of the translate_y handle is degenerate: %r" % handle_y)
    ux, uy = (bx - ax) / length, (by - ay) / length
    value = ((int(round(ax + ux * 24.0)), int(round(ay + uy * 24.0))),
             (int(round(ax + ux * 104.0)), int(round(ay + uy * 104.0))))
    _PIXEL_CACHE["value"] = value
    return value


def pick_pixel():
    return derived_viewport_pixels()[0]


def pick_op():
    return call("pick", x=pick_pixel()[0], y=pick_pixel()[1])


def drag_ops():
    """一次手柄拖拽：攒好的 grab 退役了，改成交给控件的那三个真事件（按下 / 拖动 / 松开）。"""
    pick, drag = derived_viewport_pixels()
    return [call("gizmo_mouse", phase="press", x=pick[0], y=pick[1]),
            call("gizmo_mouse", phase="move", x=drag[0], y=drag[1]),
            call("gizmo_mouse", phase="release", x=drag[0], y=drag[1])]

INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS",
              "MMDM_TAKEOVER_BYPASS")

HEX64 = r"[0-9a-f]{64}"

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) account_delta=(?P<account_delta>-?\d+) "
    r"account_lines=(?P<account_lines>\d+) record_delta=(?P<record_delta>-?\d+) "
    r"record_lines=(?P<record_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
PROPS = re.compile(
    r"^\[PROPS\] window op (?P<index>\d+) bone=(?P<bone>-?\d+) name='(?P<name>[^']*)' "
    r"frame=(?P<frame>-?\d+) has_bone=(?P<has_bone>[01]) fields=(?P<fields>\d+) "
    r"matched=(?P<matched>[01]) live=\[(?P<live>[^\]]*)\] conclusion=\[(?P<conclusion>[^\]]*)\] "
    r"pose_line=(?P<pose_line>.*)$")
STRUCTURE = re.compile(
    r"^\[STRUCTURE\] window op (?P<index>\d+) rows=(?P<rows>\d+) row_model_rows=(?P<row_model_rows>\d+) "
    r"identities_match=(?P<identities_match>[01]) has_selection=(?P<has_selection>[01]) "
    r"selected_identity='(?P<selected_identity>[^']*)' session_identity='(?P<session_identity>[^']*)' "
    r"selection_matches=(?P<selection_matches>[01])$")
GIZMO = re.compile(
    r"^\[GIZMO\] window op (?P<index>\d+) gizmo_digest=(?P<gizmo_digest>\S+) "
    r"conclusion_digest=(?P<conclusion_digest>\S+) digest_same=(?P<digest_same>[01]) "
    r"gizmo_upload=(?P<gizmo_upload>\S+) conclusion_upload=(?P<conclusion_upload>\S+) "
    r"upload_same=(?P<upload_same>[01]) edit_attempted=(?P<edit_attempted>[01]) "
    r"edit_wrote=(?P<edit_wrote>[01]) edit_bypassed=(?P<edit_bypassed>[01]) "
    r"edit_operator=(?P<edit_operator>\S+) edit_translation=(?P<edit_translation>[01]) "
    r"edit_rotation=(?P<edit_rotation>[01])$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")


def call(the_operator, **params):
    """脚本里一条算子调用的实参：算子名加参数，参数照声明点名。"""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def script_file(ops):
    """同一串调用落同一份脚本：同一串调用因此仍只起一次窗口（预算那头也不动）。"""
    key = tuple(ops)
    path = SCRIPTS.get(key)
    if key and path is None:
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        path = os.path.join(TMP, "script-%d-%02d.py" % (os.getpid(), len(SCRIPTS)))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
        SCRIPTS[key] = path
    return path


# 会落产物的 op 不进账：第二次调用要的是新产物，不是上一次那一个。
PRODUCT_OPS = ("'save_project'", "'export_baked_vmd'", "'dump_bones'")
# timeline_dump / gizmo_dump / viewport_dump 是命令行算子，不起窗口，走不到这本账。
PRODUCT_MODES = ("--shot", "--screenshot", "--viewport-dump", "--project-save")
LAUNCHES = {}
SCRIPTS = {}


def launch_key(program, argv, env):
    knobs = tuple(sorted((name, value) for name, value in env.items()
                         if name.startswith("MMDM_")))
    return (program, tuple(argv), knobs, env.get("QT_QPA_PLATFORM"))


def reusable(argv, ops):
    if any(op.startswith(PRODUCT_OPS) for op in ops):
        return False
    return not any(arg in PRODUCT_MODES for arg in argv)


def launch(program, argv, env, ops):
    key = launch_key(program, argv, env)
    for recorded, proc in LAUNCHES.get(key, ()):
        if recorded == ops:
            return proc
    proc = subprocess.run([program, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, cwd=ROOT)
    if reusable(argv, ops):
        LAUNCHES.setdefault(key, []).append((ops, proc))
    return proc


def probe_env(extra):
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return environment.exe, env


def run_probe(*ops, **kwargs):
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe got surplus keyword arguments: %r" % (kwargs,))
    argv = ["python"]
    if profile is not None:
        argv += ["--profile", profile]
    if ops:
        argv += ["--script", script_file(ops)]
    program, env = probe_env(extra)
    return launch(program, argv, env, tuple(ops))


def run_raw(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_raw got surplus keyword arguments: %r" % (kwargs,))
    program, env = probe_env({})
    return launch(program, argv, env, ())


def run_cli(*argv, **kwargs):
    if kwargs:
        raise TypeError("run_cli got surplus keyword arguments: %r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([os.path.join(ROOT, "build", "mmdm.exe"), *argv], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", env=env, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def _line_map(proc, pattern):
    out = {}
    for line in proc.stdout.splitlines():
        match = pattern.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            out[int(fields["index"])] = fields
    return out


def steps(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = STEP.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["state_fields"] = {
                m.group("key"): m.group("value").strip("'")
                for m in STATE_FIELD.finditer(fields["state"])}
            out[int(fields["index"])] = fields
    return out

def batch_digest(proc, index):
    row = window_batch.parse_batches(text_of(proc)).get(index) or {}
    value = row.get("conclusion_batch_sha256") or "-"
    if value == "-":
        raise AssertionError("the probe printed no content digest for op #%d (the reading is"
                             " conclusion_batch_sha256 on the [VIEWPORT] row):\n%s"
                             % (index, text_of(proc)[-400:]))
    return value


def assert_same_bytes_on_both_sides(test, proc, index, gizmo):
    step = steps(proc)[index]
    if step["upload"] == "-":
        #   这一拍窗口没有交新一批：拖动过程里只有那一下（pointer_move，重装配留到松开 / 确认那一下）。
        #   别的 op 交空就是问题，所以这里点名它；"两边同一批字节"在那一拍没有可判的（upload_same 因此是 0）。
        test.assertEqual(step["command"], "pointer_move", step["raw"])
        test.assertEqual(gizmo["upload_same"], "0", gizmo["raw"])
        return
    test.assertRegex(step["upload"], window_batch.IDENTITY_RE,
                     "the batch cell is not an identity: %s" % step["raw"])
    evidence = gizmo["gizmo_upload"]
    conclusion = batch_digest(proc, index)
    test.assertRegex(evidence, r"^%s$" % HEX64,
                     "the digest the operator session's evidence reports is not a sha256: %r %s"
                     % (evidence, gizmo["raw"]))
    test.assertEqual(evidence, conclusion,
                     "the bytes the operator session assembled (%s) are not the ones the window conclusion"
                     " reports for op #%d (%s) -- two assemblies over two different Scenes? %s"
                     % (evidence, index, conclusion, gizmo["raw"]))


def panel_lines(proc):
    return _line_map(proc, PROPS)


def structure_lines(proc):
    return _line_map(proc, STRUCTURE)


def gizmo_lines(proc):
    return _line_map(proc, GIZMO)


def field_map(text):
    out = {}
    for piece in text.split(","):
        if ":" not in piece:
            continue
        key, value = piece.split(":", 1)
        out[key.strip()] = value.strip()
    return out


def display_value(text):
    return round(float(text), 6)


def actions(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


PROBE_ENTRY = "python"
#: 帮助页里那一行"这里开始一个长名字"的形状（只读产品打印的文本）
A_PARAMETER_ROW = re.compile(r"^[ \t]+(?P<name>--[a-z][a-z0-9-]*)\b")


def rendered_parameters(entry):
    page = entry_page_text(run_raw("--help", entry), entry)
    return [match.group("name")[2:] for match in
            (A_PARAMETER_ROW.match(line) for line in page.split("\n")) if match is not None]


def help_versus_declaration_problems(entry, declared=None, helped=None):
    """帮助报的参数集合与入口声明 —— 两向对账，多一个少一个都要点名。"""
    wanted = gui_entries.declared_params_of(entry) if declared is None else declared
    shown = rendered_parameters(entry) if helped is None else helped
    problems = []
    for name in sorted(set(wanted) - set(shown)):
        problems.append("the entry %r declares --%s and its help starts no line with it: the rendering did not"
                        " keep up with the declaration" % (entry, name))
    for name in sorted(set(shown) - set(wanted)):
        problems.append("the help of %r prints --%s and the declaration gives that entry no such name: the help"
                        " says something the binary does not have" % (entry, name))
    return problems


def account_line_of_a_step(step):
    """这一次调用该落几行会话账：读的是产品那条算子的声明（读一次一行都不写，做一次恰好一行）；
    名字不是一条算子（窗口自己的 pointer_* / playback_ticks 那几条）就只动前台记录，会话账不动。"""
    if step["ok"] != "1":
        return 0
    name = step["command"]
    reading = declared_a_reading(name)
    if reading is None or reading:
        return 0
    return 1


FIXTURE = [call("open_model", path=FIXTURE_MODEL), call("open_motion", path=FIXTURE_MOTION)]

CLI_EXE = os.path.join(ROOT, "build", "mmdm.exe")
REFUSAL_NAMES = re.compile(r"\(only (?P<names>[^)]*)\)")
UNKNOWN_COMPONENT = "zz"


def declared_pose_component_values():
    proc = subprocess.run([CLI_EXE, "--api-json"], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT)
    if proc.returncode != 0:
        return None, "mmdm --api-json went red (rc=%s): %s" % (proc.returncode, text_of(proc)[:300])
    payload = json.loads(proc.stdout)
    for entry in (payload.get("operators") or []):
        if entry.get("name") != "edit_pose":
            continue
        for param in (entry.get("params") or []):
            if param.get("name") == "component":
                return [str(value) for value in (param.get("values") or [])], ""
    return None, "the exit does not declare edit_pose's component parameter at all"


def refusal_component_names(message):
    match = REFUSAL_NAMES.search(str(message))
    if match is None:
        return None
    return [part.strip() for part in match.group("names").split("/") if part.strip()]


def three_way_problems(declared, refused, panel):
    readings = (("the legal values the declaration carries", declared),
                ("the names the refusal line lists", refused),
                ("the live fields on the properties panel", panel))
    problems = []
    for label, reading in readings:
        if not reading:
            problems.append("pose-components: %s is an empty reading, so this comparison would spin on"
                            " nothing" % label)
        elif len(set(reading)) != len(reading):
            problems.append("pose-components: %s lists a name twice: %r" % (label, reading))
    if problems:
        return problems
    base_label, base = readings[0]
    for label, reading in readings[1:]:
        for name in sorted(set(base) - set(reading)):
            problems.append("pose-components: %s has %s and %s does not" % (base_label, name, label))
        for name in sorted(set(reading) - set(base)):
            problems.append("pose-components: %s has %s and %s does not" % (label, name, base_label))
    return problems


class ProbeCase(unittest.TestCase):
    _before_digest = None

    def assert_op_invariant(self, proc, index, *, ok, words=(), status=None, account_delta=None,
                            selection=None, pose_ok=None, digest=None, stack=None):
        blob = text_of(proc)
        step = steps(proc).get(index)
        self.assertIsNotNone(step, "the probe printed no [STEP] line for the %d-th op:\n%s" % (index, blob))
        panel = panel_lines(proc).get(index)
        structure = structure_lines(proc).get(index)
        gizmo = gizmo_lines(proc).get(index)
        self.assertIsNotNone(structure, "the %d-th op is missing its [STRUCTURE] line:\n%s" % (index, blob))
        self.assertIsNotNone(panel, "the %d-th op is missing its [PROPS] line:\n%s" % (index, blob))
        self.assertIsNotNone(gizmo, "the %d-th op is missing its [GIZMO] line:\n%s" % (index, blob))

        expected = account_line_of_a_step(step) if account_delta is None else account_delta
        #   几行账读的是产品自己那条算子的声明（a_reading）：读一次一行都不写，做一次恰好一行。
        problems = accounting_line_problems(step)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(step["account_delta"]) + int(step["record_delta"]), 1,
                         "op '%s' wrote %s session-account line(s) and %s front-end-record line(s) (expected"
                         " exactly ONE line altogether) - was this one not wired to the session?:\n%s"
                         % (step["op"], step["account_delta"], step["record_delta"], step["raw"]))
        self.assertEqual(step["account_delta"], str(expected),
                         "op '%s' grew the session account by %s lines (expected %s; the front-end record took"
                         " %s) - the account is what the session records about itself (did the widget only change its own state?)\n%s"
                         % (step["op"], step["account_delta"], expected, step["record_delta"], step["raw"]))
        self.assertEqual(step["ok"], "1" if ok else "0",
                         "the ok of op '%s' does not match the expectation: %s" % (step["op"], step["raw"]))
        if status is not None:
            self.assertEqual(step["status"], status, step["raw"])
        for word in words:
            self.assertIn(word, step["message"],
                          "the conclusion of op '%s' does not name %r: %s" % (step["op"], word, step["raw"]))
        self.assertEqual(structure["selected_identity"], structure["session_identity"],
                         "the row the structure view holds ('%s') and the row the session has selected ('%s') are"
                         " not the same -- the click did not reach the session's own selection: %s"
                         % (structure["selected_identity"], structure["session_identity"], structure["raw"]))
        self.assertEqual(structure["selection_matches"], "1", structure["raw"])
        if selection is not None:
            self.assertEqual(step["state_fields"]["selected_bone"], str(selection),
                             "selected_bone in the session conclusion does not match the expectation: %s" % step["raw"])
            wanted_row = "bone:%s" % selection if int(selection) >= 0 else "model:0"
            self.assertEqual(structure["session_identity"], wanted_row, structure["raw"])
        self.assertEqual(panel["matched"], "1",
                         "the numbers in the properties panel **live widget** and the ones in the conclusion are not the same batch (matched=0): %s\n%s"
                         % (panel["raw"], step["raw"]))
        if pose_ok is not None:
            self.assertEqual(panel["has_bone"], "1" if pose_ok else "0", panel["raw"])
        if digest is not None:
            self.assertEqual(gizmo["digest_same"], "1",
                             "the operator-session copy and the window-conclusion copy are not the same digest (two Scenes?): %s"
                             % gizmo["raw"])
            assert_same_bytes_on_both_sides(self, proc, index, gizmo)
            if self._before_digest is not None:
                if digest:
                    self.assertRegex(gizmo["gizmo_digest"], r"^%s$" % HEX64, gizmo["raw"])
                    self.assertNotEqual(gizmo["gizmo_digest"], self._before_digest,
                                        "the digest did not change after the edit (did that op write nothing at all?): %s" % gizmo["raw"])
                else:
                    self.assertEqual(gizmo["gizmo_digest"], self._before_digest,
                                     "this op must not change the digest, yet it did: %s" % gizmo["raw"])
        if stack is not None:
            depth, cursor = stack
            self.assertEqual(step["state_fields"]["undo_depth"], str(depth),
                             "the depth of the undo stack does not match the expectation: %s" % step["raw"])
            self.assertEqual(step["state_fields"]["undo_cursor"], str(cursor),
                             "the cursor of the undo stack does not match the expectation: %s" % step["raw"])
        return step, panel, structure, gizmo

    def remember_digest(self, proc, index):
        self.__class__._before_digest = gizmo_lines(proc)[index]["gizmo_digest"]
        return self.__class__._before_digest


class OneSceneTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("set_frame", frame=0), call("select_bone", index=BONE_PIVOT)] + drag_ops()
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_every_op_keeps_the_two_sides_of_the_single_session_equal(self):
        for index in sorted(gizmo_lines(self.proc)):
            gizmo = gizmo_lines(self.proc)[index]
            self.assertEqual(gizmo["digest_same"], "1", gizmo["raw"])
            assert_same_bytes_on_both_sides(self, self.proc, index, gizmo)


class StructureViewTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.pixel = pick_pixel()
        cls.ops = FIXTURE + [call("structure_row", row="bone:2"), call("structure_row", row="bone:0"),
                             call("structure_row", row="model:0"), pick_op()]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_a_row_that_does_not_exist_is_refused_by_name(self):
        proc = run_probe(*(FIXTURE + [call("structure_row", row="bone:9")]))
        self.assertNotEqual(proc.returncode, 0, "clicking a row that does not exist has to be a non-zero rc:\n%s" % text_of(proc))
        step, _, structure, _ = self.assert_op_invariant(
            proc, 2, ok=False, status="refused", words=("bone:9", "does NOT exist"), selection=-1)
        self.assertEqual(structure["identities_match"], "1", structure["raw"])
        self.assertEqual(step["state_fields"]["undo_depth"], "0", step["raw"])

    def test_the_real_character_addresses_every_bone(self):
        model = os.path.relpath(gt.require_miku(), ROOT)
        motion = os.path.relpath(gt.require_lamb(), ROOT)
        proc = run_probe(call("open_model", path=model), call("open_motion", path=motion),
                         call("structure_row", row="bone:6"))
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step, _, structure, _ = self.assert_op_invariant(proc, 2, ok=True, status="ok", selection=6)
        self.assertEqual(step["state_fields"]["bones"], "206", step["raw"])
        self.assertEqual(structure["identities_match"], "1", structure["raw"])
        self.assertEqual(structure["rows"], structure["row_model_rows"], structure["raw"])
        self.assertEqual(structure["session_identity"], "bone:6", structure["raw"])
        self.assertEqual(structure["selection_matches"], "1", structure["raw"])


class PropertiesPanelTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("select_bone", index=BONE_PIVOT), call("set_frame", frame=0),
                             call("edit_pose", component="pz", value=2), call("undo"), call("redo")]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)
        cls.original = field_map(panel_lines(cls.proc)[2]["conclusion"])
        cls._before_digest = gizmo_lines(cls.proc)[2]["gizmo_digest"]

    def test_undo_brings_the_number_and_the_bytes_back(self):
        step, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 5, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True, stack=(1, 0))
        self.assertEqual(display_value(field_map(panel["live"])["pz"]), display_value(self.original["pz"]),
                         panel["raw"])
        self.assertEqual(gizmo["gizmo_digest"], self._before_digest,
                         "after undo the digest has to be the one from before the edit: %s" % gizmo["raw"])
        self.assertRegex(step["upload"], window_batch.IDENTITY_RE, step["raw"])
        self.assertEqual(batch_digest(self.proc, 5), batch_digest(self.proc, 2),
                         "after undo the batch of bytes to upload has to be the one from before the edit: %s"
                         % step["raw"])

    def test_redo_puts_the_number_back(self):
        _, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 6, ok=True, status="ok", selection=BONE_PIVOT, pose_ok=True, stack=(1, 1))
        self.assertEqual(field_map(panel["live"])["pz"], "2", panel["raw"])
        self.assertNotEqual(gizmo["gizmo_digest"], self._before_digest, gizmo["raw"])


class KeyposeTest(ProbeCase):
    @classmethod
    def setUpClass(cls):
        cls.ops = FIXTURE + [call("select_bone", index=BONE_TIP), call("set_frame", frame=0),
                             call("trigger_action", action="mmdm_action_keypose"), call("undo"), call("redo")]
        cls.proc = run_probe(*cls.ops)
        cls.blob = text_of(cls.proc)

    def test_the_menu_item_writes_the_visible_pose_at_frame_zero(self):
        self.remember_digest(self.proc, 3)
        step, panel, _, gizmo = self.assert_op_invariant(
            self.proc, 4, ok=True, status="ok", selection=BONE_TIP, pose_ok=True,
            digest=True, stack=(1, 1))
        self.assertEqual(step["action"], "mmdm_action_keypose", step["raw"])
        self.assertEqual(step["command"], "keypose", step["raw"])
        self.assertEqual(gizmo["edit_operator"], "motion_set_key", gizmo["raw"])
        self.assertEqual(gizmo["edit_wrote"], "1", gizmo["raw"])
        self.assertIn("key pose", step["message"], step["raw"])
        before = field_map(panel_lines(self.proc)[3]["conclusion"])
        after = field_map(panel["conclusion"])
        self.assertEqual(after, before, "keying changed the pose of this frame (which is exactly what keypose must not do)")
        self.assertRegex(step["upload"], window_batch.IDENTITY_RE, step["raw"])
        self.assertEqual(batch_digest(self.proc, 4), batch_digest(self.proc, 3),
                         "the key that was written equals the pose that is displayed => the batch of bytes to"
                         " upload must not change: %s" % step["raw"])

    def test_undo_and_redo_walk_the_existing_stack(self):
        undone, _, _, gizmo = self.assert_op_invariant(
            self.proc, 5, ok=True, status="ok", selection=BONE_TIP, pose_ok=True, stack=(1, 0))
        self.assertEqual(gizmo["gizmo_digest"], self._before_digest, gizmo["raw"])
        redone, _, _, _ = self.assert_op_invariant(
            self.proc, 6, ok=True, status="ok", selection=BONE_TIP, pose_ok=True, stack=(1, 1))
        self.assertIn("keypose", undone["message"], undone["raw"])
        self.assertIn("keypose", redone["message"], redone["raw"])
        self.assertNotEqual(gizmo_lines(self.proc)[6]["gizmo_digest"], self._before_digest,
                            gizmo_lines(self.proc)[6]["raw"])


class TheDeclaredPoseComponentsTest(ProbeCase):

    OPS = FIXTURE + [call("select_bone", index=BONE_PIVOT),
                     call("edit_pose", component=UNKNOWN_COMPONENT, value=1)]

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe(*cls.OPS)
        cls.blob = text_of(cls.proc)
        cls.steps = steps(cls.proc)
        cls.panel = panel_lines(cls.proc).get(2)
        cls.declared, cls.declared_problem = declared_pose_component_values()
        cls.refused = (refusal_component_names(cls.steps[3]["message"])
                       if 3 in cls.steps else None)
        cls.panel_names = sorted(field_map(cls.panel["live"])) if cls.panel else []

    def test_changing_one_declared_value_turns_it_red_and_names_it(self):
        injected = list(self.declared)
        injected[0] = "qq"
        problems = three_way_problems(injected, self.refused, self.panel_names)
        self.assertTrue(problems, "the declaration and the window now disagree about one name and the"
                                  " criterion is still green")
        joined = "\n".join(problems)
        self.assertIn("qq", joined)
        self.assertIn(self.declared[0], joined, "when it goes red it has to name the missing one:\n%s" % joined)


class ContractTest(ProbeCase):

    def test_the_panel_widgets_live_inside_the_existing_ones(self):
        proc = run_raw("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("mmdm_structure_tree", blob, blob)
        self.assertIn("mmdm_properties_body", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
