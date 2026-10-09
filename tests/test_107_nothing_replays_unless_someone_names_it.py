#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**两次**：一次 window_probe 的窗口、一次控制端口的离屏窗口），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。交付那条路（mmdm bake）是命令行进程，不进这笔预算。
"""导出预览里，**没人点名就不重放**：一条什么都没改的命令之后，世界的帧号与那份读数原地不动。

判的是**行为与形状**（这一票不靠斜率：位置项在固定帧深上对规模是平的，斜率测不出来）：

* **窗口那条路**（`window_probe`，一次启动）：连续两条"什么都没改"的 op（`select:3` / `select:4`）之后，
  世界那一行的 `frame=` 与四枚 sha256（world / bone / pose / vertex）、以及要上传那批字节的
  `upload_frame=` / `upload=`，必须与**站在那一帧**的那条 op（`frame:5`）逐格相同。世界的帧号与那份
  读数就是这一行，判据按**格**比，不按整行文本比。
* **端口那条路**（控制端口，一次启动）：一个括号（读一次相位累计 → 跑**一条**命令 → 再读一次）里
  `evaluation_replay` 的 calls 差在普通命令上必须是 **0**（这一相是 01 那套账里的"求值重放"）。
* **点名时才跑到你那一帧**：世界落到你站的帧**后面**时（擦到远处再擦回来，帧缓存那边答得出、世界没动），
  普通命令照样 0、而且**不会把你站的帧改掉**；点名那条路（`appearance()`）才真的把世界跑回来 —— 它的
  括号里 `evaluation_replay` **> 0**，而且它答的就是你站的那一帧。
* **点名那条路的读数逐位不变**：同一个会话上，点名读一次 → 一条什么都没改的命令 → 再点名读一次，
  四格（`upload_fingerprint` / `upload_frame` / `upload_vertices` / `upload_indices`）逐位相同。
* **红线**（交付那几条路）：`mmdm bake` 照旧自带世界、照旧从起始帧跑到末帧 —— 判它写出的 manifest：
  `timeline.start/end/frames` 覆盖整段、`physics` 那块在（profile + substeps + start_frame）、产物那份
  文件真的在盘上且 sha256 与 manifest 报的相同。
* **反证能红**：同一条判据函数喂给"每条命令都重放 / 每条命令都改帧"的那一份读数必须红，并点名是哪几格；
  控制臂先自证真实读数本来是绿的。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port；窗口探针那一跑
照 tests/test_64_window_input_parity.py 的形状（同一份 Qt bin、同一个离屏平台）；真资产由
tests/ground_truth.py 定位（缺 ⇒ 红，不 skip）。读数只来自这一跑自己交出来的答案、它的相位累计、
探针那一行行结论，以及那一次 bake 的 manifest —— 不读源码。
"""
import json
import os
import platform
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import ground_truth                                   # noqa: E402 —— 真资产的定位与红契约
from test_13_gui_shell import gui_environment         # noqa: E402 —— 窗口二进制与它需要的 Qt bin
from test_92_control_port import Port                 # noqa: E402 —— 既有那个起真窗口的 harness

import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t107-export-preview-replay")

#: 记账的那一相（求值重放）与它的计数格、以及两次累计之差里的那一格。
REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
#: 那条**按需**的只读 op（分相累计）与点名要外观的那条会话命令。
PHASES_OP = "phases"
APPEARANCE_COMMAND = "appearance"
#: 点名那条答案里那四格（判据按名字取，不按位置）。
APPEARANCE_CELLS = ("upload_fingerprint", "upload_frame", "upload_indices", "upload_vertices")

#: 站在哪一帧、以及把世界甩到后面去的那一对帧（擦到远处再擦回来：帧缓存答得出，世界没动）。
STANDING_FRAME = 5
FAR_FRAME = 600
#: 那两条"什么都没改"的会话命令（同一条命令在两处判据里都用它）。
ORDINARY_COMMANDS = ("mmdm.session.select_bone(2)", "mmdm.session.set_frame(%d)" % STANDING_FRAME)
#: 探针那串 op：先站到 5，再连着选两根骨（什么都没改）。
PROBE_FRAME_OP = "frame:%d" % STANDING_FRAME
PROBE_ORDINARY_OPS = ("select:3", "select:4")
#: 探针那一行的形状（只取这一票判的那几格）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>[0-9]+) (?P<op>[^ ]+) ok=(?P<ok>[01]) status=(?P<status>[^ ]+) "
    r"action=(?P<action>[^ ]+) command=(?P<command>[^ ]+) log_delta=(?P<log_delta>-?[0-9]+) "
    r"log_lines=(?P<log_lines>[0-9]+) upload=(?P<upload>[^ ]+) viewport=(?P<viewport>[^ ]+) "
    r"upload_vertices=(?P<upload_vertices>[0-9]+) upload_indices=(?P<upload_indices>[0-9]+) "
    r"upload_frame=(?P<upload_frame>-?[0-9]+) ")
PHYSICS = re.compile(
    r"^\[PHYSICS\] window op (?P<index>[0-9]+) has_session=(?P<has_session>[01]) profile=(?P<profile>[^ ]+) "
    r"origin=(?P<origin>[^ ]+) substeps=(?P<substeps>[0-9]+) step_seconds=(?P<step_seconds>[^ ]+) "
    r"stepper=(?P<stepper>[01]) advanced=(?P<advanced>[01]) frame=(?P<frame>-?[0-9]+) "
    r"bones=(?P<bones>[0-9]+) world_sha256=(?P<world_sha256>[^ ]+) bone_sha256=(?P<bone_sha256>[^ ]+) "
    r"pose_sha256=(?P<pose_sha256>[^ ]+) vertex_sha256=(?P<vertex_sha256>[^ ]+)")
#: 世界的帧号与"那份读数"（判据按这些**格**比）。
WORLD_CELLS = ("frame", "world_sha256", "bone_sha256", "pose_sha256", "vertex_sha256")
#: 要上传那批字节那两格（窗口那条路点名读出来的）。
UPLOAD_CELLS = ("upload_frame", "upload")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

#: 交付那条路：命令行 bake（它自带世界、自己从起始帧跑到末帧）。
BAKE_FIXTURE_MODEL = "assets/fixtures/chain-hang.pmx"
BAKE_FIXTURE_MOTION = "assets/fixtures/chain-hang.vmd"
BAKE_PROFILE = "profiles/stable.json"


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def differs(before, after, cells):
    """两处读数在**这几格**上不一样的地方：逐格比，不一样就点名那一格（判据与反证臂共用它）。"""
    problems = []
    for cell in cells:
        was = before.get(cell)
        now = after.get(cell)
        if was != now:
            problems.append("%s: %s was %r and is now %r" % ("one cell moved", cell, was, now))
    return problems


def kept_problems(label, standing, after, cells):
    """一条命令之后那几格必须原地不动：不一样就点名是哪几格。"""
    problems = differs(standing, after, cells)
    if not problems:
        return []
    return ["%s: the frame the world stands on and its own reading are supposed to stay put over a"
            " command that changed nothing, but %s" % (label, "; ".join(problems))]


def replay_of(delta):
    """一个括号里那一相跑了几次；不是一个计数就交回 None（缺格与不是计数分开判）。"""
    if not isinstance(delta, dict):
        return None
    reading = delta.get(REPLAY_PHASE)
    if not isinstance(reading, dict):
        return None
    calls = reading.get(CALLS_KEY)
    if isinstance(calls, bool) or not isinstance(calls, int):
        return None
    return calls


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设只有六个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)}
    return delta


def ordinary_replay_problems(label, delta):
    """一条只读命令**不**该让求值重放那一相长起来（这就是"没点名就不重放"）。"""
    calls = replay_of(delta)
    if calls is None:
        return ["%s: this bracket carries no call count for %s (the reading is %r)"
                % (label, REPLAY_PHASE, (delta or {}).get(REPLAY_PHASE))]
    if calls != 0:
        return ["%s: a command that changed nothing left the evaluator replaying %d time(s) (%s) - in"
                " export preview nothing replays unless a request names it"
                % (label, calls, json.dumps((delta or {}).get(REPLAY_PHASE)))]
    return []


def named_run_problems(label, ordinary, named, cell):
    """世界落到后面时：普通命令照样 0、且不把你站的帧改掉；点名那条路才真的跑回来。"""
    problems = []
    if ordinary.get("frame") != named.get("frame"):
        problems.append("%s: the ordinary command stood on frame %r and the named read answered frame"
                        " %r: a command that changed nothing must not move the frame you stand on"
                        % (label, ordinary.get("frame"), named.get("frame")))
    if ordinary.get("replay") != 0:
        problems.append("%s: the ordinary command replayed %r time(s) while nobody named it"
                        % (label, ordinary.get("replay")))
    if not isinstance(named.get("replay"), int) or named.get("replay") <= 0:
        problems.append("%s: naming it answered for frame %r but replayed %r time(s): the world only"
                        " runs to the frame you stand on when a request names it"
                        % (label, named.get("frame"), named.get("replay")))
    if named.get(cell) != named.get("frame"):
        problems.append("%s: the named read answered %s=%r while the session stands on frame %r"
                        % (label, cell, named.get(cell), named.get("frame")))
    return problems


def bake_problems(label, report):
    """交付那条路：自带世界、从起始帧跑到末帧、产物真的在盘上。"""
    problems = []
    if report.get("returncode") != 0:
        problems.append("%s: the command line bake did not conclude (rc=%r): %s"
                        % (label, report.get("returncode"), fold(report.get("text"))))
        return problems
    timeline = report.get("timeline") or {}
    physics = report.get("physics") or {}
    start = timeline.get("start")
    end = timeline.get("end")
    frames = timeline.get("frames")
    if not isinstance(start, int) or not isinstance(end, int) or not isinstance(frames, int):
        problems.append("%s: the manifest carries no frame range (%r)"
                        % (label, json.dumps(timeline)))
    elif frames != end - start + 1:
        problems.append("%s: the manifest says frames %s..%s (%r frame(s), the range is %r) - the bake"
                        " is supposed to run every frame of the range it was asked for"
                        % (label, start, end, frames, end - start + 1))
    if not physics.get("profile_name") or not isinstance(physics.get("substeps"), int):
        problems.append("%s: the manifest carries no physics block of its own (%r): the bake brings its"
                        " own world, it does not borrow anybody's" % (label, json.dumps(physics)))
    elif physics.get("start_frame") != start:
        problems.append("%s: the world is seeded at frame %r while the bake starts at %r"
                        % (label, physics.get("start_frame"), start))
    outputs = report.get("outputs") or []
    product = outputs[0] if outputs else {}
    written = report.get("product_sha256")
    if not product.get("sha256"):
        problems.append("%s: the manifest names no product (%r)" % (label, json.dumps(outputs)))
    elif written != product.get("sha256"):
        problems.append("%s: the product on disk has sha256 %r while the manifest says %r"
                        % (label, written, product.get("sha256")))
    printed = report.get("printed_sha256")
    if printed and printed != product.get("sha256"):
        problems.append("%s: the run printed product sha256 %r while the manifest says %r"
                        % (label, printed, product.get("sha256")))
    return problems


class InExportPreviewNothingReplaysUnlessSomeoneNamesItTest(unittest.TestCase):
    """一台离屏窗口 + 一个窗口探针：没点名时世界的帧号与读数原地不动，点名那条路才跑到你站的那一帧。"""

    @classmethod
    def setUpClass(cls):
        #   真资产先定位：缺了要红，而红之前不该先付一次窗口冷启。
        cls.model = ground_truth.require_miku()
        cls.motion = ground_truth.require_lamb()
        cls.port = Port(label="t107-replay")
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        for label, code in (("open_model", "mmdm.session.open_model(%r)" % cls.model),
                            ("open_motion", "mmdm.session.open_motion(%r)" % cls.motion)):
            answer = cls.run_script(code)
            if not answer.get("ok"):
                raise AssertionError("%s did not run: %s" % (label, fold(json.dumps(answer))))
        cls.run_script("mmdm.session.select_bone(0)")
        cls.run_script("mmdm.session.set_frame(%d)" % STANDING_FRAME)

        #   括号一：两条"什么都没改"的会话命令（同一条命令不许长起求值重放那一相）。
        cls.ordinary_brackets = [cls.bracket(code) for code in ORDINARY_COMMANDS]
        #   点名那条读数：同一条命令在**什么都没改**的那条命令前后逐位相同。
        cls.named_before = cls.named_cells()
        cls.between = cls.run_script(ORDINARY_COMMANDS[0])
        cls.named_after = cls.named_cells()

        #   把世界甩到后面去：擦到远处（它自己跑过去），再擦回来（帧缓存答得出、世界没动）。
        cls.far = cls.bracket("mmdm.session.set_frame(%d)" % FAR_FRAME)
        cls.back = cls.bracket("mmdm.session.set_frame(%d)" % STANDING_FRAME)
        #   世界落在后面时：普通命令照样 0，点名那条路才把它跑回来。
        cls.lag_ordinary = cls.bracket(ORDINARY_COMMANDS[0])
        cls.lag_named = cls.bracket("mmdm.session.%s()" % APPEARANCE_COMMAND)
        cls.lag_named["cells"] = cls.named_cells()

        #   窗口探针那一跑（第二条窗口冷启）：同一串 op 里的三条读数。
        cls.probe = cls.run_probe()

        #   交付那条路（命令行进程，不进窗口预算）。
        cls.bake = cls.run_bake()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一跑里的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request, read_timeout=900)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def phases(cls):
        block = cls.ask({"op": PHASES_OP}).get(PHASES_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def bracket(cls, code):
        """一个括号：读一次、跑**一条**命令、再读一次。原始数字在这里就打出来。"""
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        delta = delta_of(before, after)
        record = {"code": code, "answer": answer, "delta": delta,
                  "frame": (answer.get("state") or {}).get("frame"),
                  "replay": replay_of(delta), "duration_ms": answer.get("duration_ms")}
        print("[T107] bracket %s: frame=%r duration_ms=%r %s"
              % (code, record["frame"], record["duration_ms"], json.dumps(delta)))
        return record

    @classmethod
    def named_cells(cls):
        """点名那条命令的答案：只要那四格（值原样印出来，判据读的就是它）。"""
        answer = cls.run_script("import json\nprint('NAMED', json.dumps(mmdm.session.%s(), sort_keys=True))"
                                % APPEARANCE_COMMAND)
        for line in (answer.get("text") or "").splitlines():
            if line.startswith("NAMED "):
                cells = json.loads(line[6:])
                return {name: cells.get(name) for name in APPEARANCE_CELLS}
        raise AssertionError("the named request printed no answer: %s" % fold(json.dumps(answer)))

    @classmethod
    def run_probe(cls):
        """窗口探针那一跑：一串 op，一行行结论（判据读的就是那几格）。"""
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        ops = ["open-model:" + cls.model, "open-motion:" + cls.motion, PROBE_FRAME_OP]
        ops += list(PROBE_ORDINARY_OPS)
        argv = [environment.exe, "window_probe", "--profile", "stable"]
        for op in ops:
            argv += ["--op", op]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900, env=env, cwd=ROOT)
        steps, physics = {}, {}
        for line in (proc.stdout or "").splitlines():
            stepped = STEP.match(line.strip())
            if stepped is not None:
                steps[int(stepped.group("index"))] = stepped.groupdict()
            physical = PHYSICS.match(line.strip())
            if physical is not None:
                physics[int(physical.group("index"))] = physical.groupdict()
        report = {"ops": ops, "returncode": proc.returncode, "text": proc.stdout + proc.stderr,
                  "steps": steps, "physics": physics}
        print("[T107] probe rc=%r ops=%s" % (proc.returncode, json.dumps(ops)))
        for index in sorted(set(steps) | set(physics)):
            print("[T107]   op %d %s" % (index, (steps.get(index) or {}).get("op")))
            print("[T107]     step   %s"
                  % json.dumps({name: (steps.get(index) or {}).get(name)
                                for name in UPLOAD_CELLS}))
            print("[T107]     world  %s"
                  % json.dumps({name: (physics.get(index) or {}).get(name) for name in WORLD_CELLS}))
        return report

    @classmethod
    def run_bake(cls):
        """交付那条路：命令行 bake（自己的进程，自己的世界，整段范围）。"""
        output = os.path.join(TMP, "bake")
        os.makedirs(output, exist_ok=True)
        argv = [os.path.join(ROOT, "build", "mmdm.exe"), "bake",
                "--model", BAKE_FIXTURE_MODEL, "--motion", BAKE_FIXTURE_MOTION,
                "--profile", BAKE_PROFILE, "--output-dir", output]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=900, cwd=ROOT)
        report = {"argv": argv, "returncode": proc.returncode, "text": proc.stdout + proc.stderr}
        printed = re.search(r"sha256 ([0-9a-f]{64})", proc.stdout or "")
        if printed is not None:
            report["printed_sha256"] = printed.group(1)
        manifest_path = os.path.join(output, "manifest.json")
        print("[T107] bake rc=%r output=%s" % (proc.returncode, output))
        for line in (proc.stdout or "").splitlines():
            if line.startswith("[OK] bake") or line.startswith("[FAIL] bake"):
                print("[T107]   %s" % line.strip())
        if not os.path.isfile(manifest_path):
            report["timeline"], report["physics"], report["outputs"] = {}, {}, []
            return report
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        report["timeline"] = manifest.get("timeline") or {}
        report["physics"] = manifest.get("physics") or {}
        report["outputs"] = manifest.get("outputs") or []
        print("[T107]   manifest timeline=%s physics=%s"
              % (json.dumps(report["timeline"]),
                 json.dumps({name: report["physics"].get(name)
                             for name in ("profile_name", "substeps", "start_frame")})))
        for product in report["outputs"]:
            written = os.path.join(output, os.path.basename(product.get("path") or ""))
            if os.path.isfile(written):
                import hashlib
                with open(written, "rb") as handle:
                    report["product_sha256"] = hashlib.sha256(handle.read()).hexdigest()
            print("[T107]   product %s bytes=%r sha256=%s on-disk=%s"
                  % (product.get("path"), product.get("bytes"), product.get("sha256"),
                     report.get("product_sha256")))
        return report

    # ---- 判据 ----

    def test_the_window_keeps_the_frame_and_its_reading_over_two_commands_that_changed_nothing(self):
        report = self.probe
        print("[T107] the premise: %s, %s cpu(s), offscreen window, the real fixtures (%s / %s)"
              % (platform.platform(), os.cpu_count(), os.path.basename(self.model),
                 os.path.basename(self.motion)))
        self.assertEqual(report["returncode"], 0,
                         "the window probe did not conclude: %s" % fold(report["text"]))
        standing = report["physics"].get(2) or {}
        self.assertEqual(int((report["steps"].get(2) or {}).get("upload_frame", -1)), STANDING_FRAME,
                         "the op that stood on frame %d did not upload that frame: %s"
                         % (STANDING_FRAME, json.dumps(report["steps"].get(2))))
        problems = []
        for index, op in ((3, PROBE_ORDINARY_OPS[0]), (4, PROBE_ORDINARY_OPS[1])):
            step = report["steps"].get(index) or {}
            world = report["physics"].get(index) or {}
            problems += kept_problems("the window op %r" % op, standing, world, WORLD_CELLS)
            problems += kept_problems("the window op %r" % op, report["steps"].get(2) or {}, step,
                                      UPLOAD_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_command_that_changed_nothing_leaves_the_replay_phase_alone(self):
        problems = []
        for bracket in self.ordinary_brackets:
            problems += ordinary_replay_problems("the command %r" % bracket["code"], bracket["delta"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_naming_it_runs_the_world_to_the_frame_you_stand_on(self):
        #   世界甩到后面去的那两条命令先按各自的面貌打出来（一条自己跑、一条靠帧缓存答）。
        print("[T107] the world was pushed away by %s (replay=%r) and answered again by %s (replay=%r)"
              % (self.far["code"], self.far["replay"], self.back["code"], self.back["replay"]))
        problems = ordinary_replay_problems("the command %r" % self.lag_ordinary["code"],
                                           self.lag_ordinary["delta"])
        #   点名那条路的读数（那四格）与它那个括号的相位计数合在一处判：一个形状，两条读数。
        named = dict(self.lag_named)
        named.update(self.lag_named.get("cells") or {})
        problems += named_run_problems("naming it", self.lag_ordinary, named, "upload_frame")
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(self.lag_ordinary["frame"], STANDING_FRAME,
                         "the command that changed nothing moved the frame the session stands on"
                         " (%r instead of %r): %s"
                         % (self.lag_ordinary["frame"], STANDING_FRAME,
                            json.dumps(self.lag_ordinary["answer"].get("state"))))

    def test_the_named_reading_is_bit_for_bit_the_same_across_a_command_that_changed_nothing(self):
        print("[T107] the named reading before the command: %s" % json.dumps(self.named_before))
        print("[T107] the named reading after the command:  %s" % json.dumps(self.named_after))
        problems = kept_problems("the named reading", self.named_before, self.named_after,
                                 APPEARANCE_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(self.named_after.get("upload_frame")), STANDING_FRAME,
                         "the named read answered another frame than the one the session stands on:"
                         " %s" % json.dumps(self.named_after))
        self.assertTrue(HEX64.match(str(self.named_after.get("upload_fingerprint"))),
                        "the named read answered no upload fingerprint: %s"
                        % json.dumps(self.named_after))
        self.assertGreater(int(self.named_after.get("upload_vertices") or 0), 0,
                           "the named read answered a batch with no vertex in it: %s"
                           % json.dumps(self.named_after))
        self.assertGreater(int(self.named_after.get("upload_indices") or 0), 0,
                           "the named read answered a batch with no index in it: %s"
                           % json.dumps(self.named_after))

    def test_the_delivery_path_still_bakes_the_whole_range_with_its_own_world(self):
        problems = bake_problems("the command line bake", self.bake)
        self.assertEqual(problems, [], "\n".join(problems))
        for product in self.bake.get("outputs") or []:
            self.assertTrue(product.get("bytes") or 0,
                            "the bake wrote an empty product: %s" % json.dumps(product))

    def test_every_command_moving_the_frame_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数喂给"每条命令都改帧"的那一份读数必须红，并点名是哪几格。
        report = self.probe
        standing = report["physics"].get(2) or {}
        control = kept_problems("the window op %r" % PROBE_ORDINARY_OPS[0], standing,
                                (report["physics"].get(3) or {}), WORLD_CELLS)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        moved = dict(standing)
        moved["frame"] = 0
        problems = kept_problems("the window op %r" % PROBE_ORDINARY_OPS[0], standing, moved,
                                 WORLD_CELLS)
        self.assertTrue(problems, "a reading that moved the frame is still judged as fine => this"
                                  " criterion spins on nothing")
        self.assertIn("frame", "\n".join(problems),
                      "when it goes red it has to name the cell it judged: %s" % problems)

    def test_every_command_replaying_turns_the_named_arm_red(self):
        #   反证臂：那个形状的判据喂给"普通命令也在重放 / 点名那条路一次都不跑"的那一份读数必须红。
        good = {"frame": STANDING_FRAME, "replay": 0, "upload_frame": STANDING_FRAME,
                "replay_calls": 2}
        control = ["%s" % item for item in named_run_problems(
            "naming it", {"frame": STANDING_FRAME, "replay": 0},
            {"frame": STANDING_FRAME, "replay": 2, "upload_frame": STANDING_FRAME}, "upload_frame")]
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        problems = named_run_problems(
            "naming it", {"frame": STANDING_FRAME, "replay": 2},
            {"frame": STANDING_FRAME, "replay": 0, "upload_frame": STANDING_FRAME}, "upload_frame")
        self.assertTrue(problems, "an ordinary command that replayed and a named read that did not"
                                  " are still judged as fine => that criterion spins on nothing")
        self.assertIn("replay", "\n".join(problems))
        #   这一臂的读数取自同一跑：普通命令那个括号里真的报了个 0（控制臂）。
        measured = replay_of(self.lag_ordinary["delta"])
        self.assertEqual(measured, 0, "the ordinary bracket in this run reported %r" % (measured,))
        self.assertTrue(good.get("replay_calls") is not None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
