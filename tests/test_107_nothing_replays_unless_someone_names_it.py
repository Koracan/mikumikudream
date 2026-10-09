#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**两次**：一次 window_probe 的窗口、一次控制端口的离屏窗口），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来的
#   （数在 subprocess.Popen 那条缝上），不是按耗时估的。交付那条路（mmdm bake）是命令行进程，不进这笔预算。
"""导出预览里，**没人点名就不重放**：挪游标只挪游标，世界只在有人点名要一个需要它的读数时才走过去。

判的是**行为与形状**（这一票不靠斜率：位置项在固定帧深上对规模是平的，斜率测不出来）：

* **挪游标那条路**（`set_frame`）：游标真的到了你点的那一帧（`state.frame` 读得到），而世界的帧号
  （`state.world_frame`）**一个数都不动**，01 那套相位读数里"求值重放"那一相**不增长** —— 状态里那两格
  **分开报**，不把"这一帧还没算"答成"世界就在这里"。
* **点名那条路**（`appearance()`）：世界一次**有界的追赶**到你站的那一帧（那一相增长、且只走它自己那一段），
  答的就是那一帧、那批字节；世界已经在那一帧时它一次都不跑。
* **追赶只付自己那一段**：同一个目标帧（900）从起始帧走过去与从 800 走过去，两笔账差一个数量级 —— 世界
  不会每次都从头重放。（导出预览下**往回**擦仍要**重建**：那一条不变，判据里如实把哪几次付了、付了多少打出来。）
* **越界照旧具名拒绝**：跳过求值不许把越界检查也丢掉（游标与世界都留在原地）。
* **窗口那条路**（`window_probe`）：要画的那一方自己点名，所以连续两条"什么都没改"的 op 之后，世界的帧号、
  四枚 sha256 与要上传那批字节逐格相同（它要画的那一帧照旧看得见）。
* **红线**（交付那几条路）：`mmdm bake` 照旧自带世界、照旧从起始帧跑到末帧。
* **反证能红**：同一条判据函数喂给"挪游标也跑世界 / 点名不跑世界"的那一份读数必须红，并点名是哪几格；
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

#: 记账的那一相（求值重放）与它的计数格、以及那条**按需**的只读 op（分相累计）。
REPLAY_PHASE = "evaluation_replay"
CALLS_KEY = "calls"
PHASES_OP = "phases"
#: 点名要外观的那条会话命令，与它答案里那四格。
APPEARANCE_COMMAND = "appearance"
APPEARANCE_CELLS = ("upload_fingerprint", "upload_frame", "upload_indices", "upload_vertices")
#: 会话状态里"世界真的停在哪一帧"那一格（与游标那格分开）。
WORLD_CELL = "world_frame"
CURSOR_CELL = "frame"

#: 那一串"挪游标/点名"的走法：先站到 5 点名一次（世界从起始帧走到 5），然后
#: 900（从这里起世界第一次走到它）/ 100（往回 ⇒ 重建）/ 900（只补 100→900 那一段）/
#: 200（往回 ⇒ 重建）/ 800（只补 200→800）/ 900（只补 800→900：同一目标帧的第二笔账）。
CURSOR_WALK = (5, 900, 100, 900, 200, 800, 900)
#: 那两笔"同一个目标帧（900）"的账：第一次从起始帧起、最后一次只补最后一段。
FAR_FRAME = 900
NEAR_FRAME = 800
#: 追赶那一笔的闸：只补自己那一段 ⇒ 最后那一笔远小于第一次那一笔（同一次真跑里的两个数）。
SEGMENT_RATIO = 3.0
#: 越界那一条（照旧具名拒绝：游标与世界都留在原地）。
OUT_OF_RANGE_FRAME = 999999
#: 探针那串 op：先站到 5，再连着选两根骨（什么都没改）。
PROBE_FRAME_OP = "frame:5"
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


def delta_of(before, after):
    """两次累计读数之差：按**名字**减，不假设顺序，也不假设只有六个名字。"""
    delta = {}
    for name in sorted(set(before) | set(after)):
        was = before.get(name) if isinstance(before.get(name), dict) else {}
        now = after.get(name) if isinstance(after.get(name), dict) else {}
        delta[name] = {CALLS_KEY: int(now.get(CALLS_KEY) or 0) - int(was.get(CALLS_KEY) or 0)}
    return delta


def replay_of(delta):
    """一个括号里那一相跑了几次；不是一个计数就交回 None（缺格与不是计数分开判）。"""
    if not isinstance(delta, dict) or not isinstance(delta.get(REPLAY_PHASE), dict):
        return None
    calls = delta[REPLAY_PHASE].get(CALLS_KEY)
    return calls if isinstance(calls, int) and not isinstance(calls, bool) else None


def cursor_problems(label, before, after):
    """挪游标那一笔：游标真的到了，世界一个数都不动，求值重放那一相不增长。"""
    problems = []
    if after.get(CURSOR_CELL) != after.get("target"):
        problems.append("%s: the cursor was supposed to stand on frame %r and the answer says %r"
                        % (label, after.get("target"), after.get(CURSOR_CELL)))
    if after.get(WORLD_CELL) != before.get(WORLD_CELL):
        problems.append("%s: moving the cursor moved the world too: %s was %r and is now %r (%s)"
                        % (label, WORLD_CELL, before.get(WORLD_CELL), after.get(WORLD_CELL),
                           json.dumps(after.get("delta"))))
    if after.get("replay") != 0:
        problems.append("%s: moving the cursor left the evaluator replaying %r time(s) (%s) - in export"
                        " preview a command that only moves the cursor does not run the world"
                        % (label, after.get("replay"), json.dumps(after.get("delta"))))
    return problems


def named_run_problems(label, after):
    """点名那一笔：世界还没到就一次有界地追赶过去（已经站在那儿就一次都不跑），答的是你站的那一帧。"""
    problems = []
    replay = after.get("replay")
    already_there = after.get("world_before") == after.get(CURSOR_CELL)
    if not isinstance(replay, int) or (replay != 0 if already_there else replay <= 0):
        problems.append("%s: naming it answered for frame %r while the world stood on frame %r and"
                        " %s replayed %r time(s) of %s: naming is what runs the world to the frame the"
                        " cursor stands on, and only when it is not there yet (state=%s)"
                        % (label, after.get(CURSOR_CELL), after.get("world_before"),
                           "it" if already_there else "it should have", replay, REPLAY_PHASE,
                           json.dumps(after.get("state"))))
    if after.get(WORLD_CELL) != after.get(CURSOR_CELL):
        problems.append("%s: after the named read the cursor stands on frame %r while the world stands"
                        " on frame %r: the named read is supposed to have run it there"
                        % (label, after.get(CURSOR_CELL), after.get(WORLD_CELL)))
    if after.get("upload_frame") != after.get(CURSOR_CELL):
        problems.append("%s: the named read answered upload_frame=%r while the cursor stands on frame"
                        " %r" % (label, after.get("upload_frame"), after.get(CURSOR_CELL)))
    return problems


def segment_problems(label, first, last, ratio):
    """同一个目标帧的两笔账：最后一次只补它自己那一段 ⇒ 远小于第一次（从起始帧起那一笔）。"""
    if not isinstance(first, (int, float)) or not isinstance(last, (int, float)):
        return ["%s: this run reported no milliseconds for the two visits (%r / %r)"
                % (label, first, last)]
    if first <= 0:
        return ["%s: the first visit reported %r ms; with no cost at all nothing can be compared"
                % (label, first)]
    if last * ratio > first:
        return ["%s: the visit that only had to catch up over the last segment cost %r ms while the"
                " first visit (from the start frame) cost %r ms: a catch-up is supposed to pay only"
                " the segment it walks, not the whole range again (ratio %r > %r)"
                % (label, last, first, round(last / first, 3), ratio)]
    return []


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
    """一台离屏窗口 + 一个窗口探针：挪游标只挪游标，世界只在点名时走过去，窗口那条路照旧看得见那一帧。"""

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

        #   同一条命令在**什么都没改**时的两条判据（票 06 原来那两条，留着）：括号里的求值重放 0，
        #   点名那条读数在它前后逐位相同。
        cls.quiet = [cls.bracket("mmdm.session.set_frame(%d)" % CURSOR_WALK[0]),
                     cls.bracket("mmdm.session.select_bone(2)")]
        cls.named_before = cls.named_cells()
        cls.between = cls.run_script("mmdm.session.select_bone(2)")
        cls.named_after = cls.named_cells()

        #   那一串走法：每一步都是「挪游标 + 点名」，两笔账分开读。
        cls.walk = []
        for target in CURSOR_WALK:
            before = cls.snapshot()
            cursor = cls.bracket("mmdm.session.set_frame(%d)" % target)
            cursor["target"] = target
            cursor["before"] = before
            named = cls.bracket("mmdm.session.%s()" % APPEARANCE_COMMAND)
            named["target"] = target
            named["cells"] = cls.named_cells()
            named["upload_frame"] = (named["cells"] or {}).get("upload_frame")
            named["duration_ms"] = named["answer"].get("duration_ms")
            #   这一笔是从哪一帧起跑的（挪游标之后世界停在哪一帧）：世界已经站在目标帧上时它
            #   一次都不许跑，否则一次有界的追赶。
            named["world_before"] = cursor["world"]
            cls.walk.append((cursor, named))

        #   越界那一条：跳过求值不许把越界检查丢掉。
        cls.out_of_range_before = cls.snapshot()
        cls.out_of_range = cls.bracket("mmdm.session.set_frame(%d)" % OUT_OF_RANGE_FRAME)
        cls.out_of_range_after = cls.snapshot()

        #   世界已经站在你那一帧时，点名那条路一次都不该跑。
        cls.settled = cls.bracket("mmdm.session.%s()" % APPEARANCE_COMMAND)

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
    def snapshot(cls):
        """会话此刻那两格（游标 + 世界）**摊平**成一份读数 —— 挪游标那一条判据要的前一份。"""
        answer = cls.run_script("mmdm.session.state()")
        state = answer.get("state") or {}
        return {"state": state, CURSOR_CELL: state.get(CURSOR_CELL),
                WORLD_CELL: state.get(WORLD_CELL)}

    @classmethod
    def bracket(cls, code):
        """一个括号：读一次、跑**一条**命令、再读一次。原始数字在这里就打出来。"""
        before = cls.phases()
        answer = cls.run_script(code)
        after = cls.phases()
        state = answer.get("state") or {}
        delta = delta_of(before, after)
        #   那几格**摊平**放进这一条读数里（判据按名字取：frame / world_frame / replay / upload_frame）。
        record = {"code": code, "answer": answer, "delta": delta, "state": state,
                  CURSOR_CELL: state.get(CURSOR_CELL), WORLD_CELL: state.get(WORLD_CELL),
                  "cursor": state.get(CURSOR_CELL), "world": state.get(WORLD_CELL),
                  "replay": replay_of(delta), "upload_frame": None,
                  "duration_ms": answer.get("duration_ms")}
        print("[T107] bracket %-34s ok=%-5s cursor=%-5s world=%-5s duration_ms=%-6s replay=%-4s %s"
              % (code, answer.get("ok"), record["cursor"], record["world"],
                 record["duration_ms"], record["replay"], json.dumps(delta)))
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
        import hashlib
        for product in report["outputs"]:
            written = os.path.join(output, os.path.basename(product.get("path") or ""))
            if os.path.isfile(written):
                with open(written, "rb") as handle:
                    report["product_sha256"] = hashlib.sha256(handle.read()).hexdigest()
            print("[T107]   product %s bytes=%r sha256=%s on-disk=%s"
                  % (product.get("path"), product.get("bytes"), product.get("sha256"),
                     report.get("product_sha256")))
        return report

    # ---- 判据 ----

    def test_moving_the_cursor_does_not_run_the_world(self):
        print("[T107] the premise: %s, %s cpu(s), offscreen window, the real fixtures (%s / %s)"
              % (platform.platform(), os.cpu_count(), os.path.basename(self.model),
                 os.path.basename(self.motion)))
        problems = []
        for index, target in enumerate(CURSOR_WALK):
            cursor, _named = self.walk[index]
            problems += cursor_problems("moving the cursor to frame %d" % target, cursor["before"],
                                        cursor)
        self.assertEqual(problems, [], "\n".join(problems))
        #   移到很远的一帧也一样：游标到了，世界的帧号与那一相都不动。
        far = self.walk[1][0]
        print("[T107] the far cursor move: cursor=%r world=%r replay=%r (was world=%r)"
              % (far["cursor"], far["world"], far["replay"],
                 (far["before"].get("state") or {}).get(WORLD_CELL)))
        self.assertNotEqual(far["world"], far["cursor"],
                            "the far cursor move ended with the world already standing on the cursor"
                            " frame: the world must not be run by the move itself")

    def test_naming_it_runs_the_world_to_the_frame_the_cursor_stands_on(self):
        problems = []
        for index, target in enumerate(CURSOR_WALK):
            _cursor, named = self.walk[index]
            problems += named_run_problems("naming the appearance at frame %d" % target, named)
            self.assertRegex(str((named["cells"] or {}).get("upload_fingerprint")), HEX64,
                             "the named read at frame %d answered no upload fingerprint: %s"
                             % (target, json.dumps(named["cells"])))
        self.assertEqual(problems, [], "\n".join(problems))
        #   世界已经站在那一帧时，点名那条路一次都不跑（否则它就是在替别人重放）。
        self.assertEqual(self.settled["replay"], 0,
                         "a named read with the world already on that frame replayed %r time(s): %s"
                         % (self.settled["replay"], json.dumps(self.settled["delta"])))

    def test_the_catch_up_pays_only_the_segment_it_walks(self):
        #   同一个目标帧（900）的两笔账：第一次从起始帧起，最后一次只补 800→900 那一段。
        first = self.walk[1][1]["duration_ms"]
        last = self.walk[6][1]["duration_ms"]
        print("[T107] the two visits to frame %d: from the start frame %r ms, from frame %d %r ms"
              % (FAR_FRAME, first, NEAR_FRAME, last))
        for index, (cursor, named) in enumerate(self.walk):
            print("[T107]   step %d cursor=%-5s world=%-5s cursor-replay=%-4s named-ms=%-7s named-replay=%s"
                  % (index, cursor["target"], cursor["world"], cursor["replay"],
                     named["duration_ms"], named["replay"]))
        problems = segment_problems("the second visit to frame %d" % FAR_FRAME, first, last,
                                    SEGMENT_RATIO)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_a_cursor_move_out_of_range_is_still_refused(self):
        answer = self.out_of_range["answer"]
        print("[T107] set_frame(%d): ok=%r refused=%r cursor=%r world=%r"
              % (OUT_OF_RANGE_FRAME, answer.get("ok"), answer.get("refused"),
                 (self.out_of_range_after.get("state") or {}).get(CURSOR_CELL),
                 (self.out_of_range_after.get("state") or {}).get(WORLD_CELL)))
        self.assertFalse(answer.get("ok"), "an out-of-range cursor move was not refused: %s"
                         % fold(json.dumps(answer)))
        #   端口那条路把拒绝当成一次"脚本没跑完"：消息在 text 或 traceback 里（拒绝本身有 refused 那一格）。
        said = str(answer.get("text") or "") + str(answer.get("traceback") or "")
        self.assertIn("not in [start, end]", said,
                      "the refusal does not name the range it judged: %s" % fold(json.dumps(answer)))
        self.assertTrue(answer.get("refused"), "the refusal is not marked as a refusal: %s"
                        % fold(json.dumps(answer)))
        before = self.out_of_range_before.get("state") or {}
        after = self.out_of_range_after.get("state") or {}
        self.assertEqual(after.get(CURSOR_CELL), before.get(CURSOR_CELL),
                         "the refused move still moved the cursor: %r -> %r"
                         % (before.get(CURSOR_CELL), after.get(CURSOR_CELL)))
        self.assertEqual(after.get(WORLD_CELL), before.get(WORLD_CELL),
                         "the refused move still moved the world: %r -> %r"
                         % (before.get(WORLD_CELL), after.get(WORLD_CELL)))
        self.assertEqual(self.out_of_range["replay"], 0,
                         "the refused move ran the world: %s" % json.dumps(self.out_of_range["delta"]))

    def test_a_command_that_changed_nothing_leaves_the_replay_phase_alone(self):
        problems = []
        for bracket in self.quiet:
            if bracket["replay"] != 0:
                problems.append("the command %r left the evaluator replaying %r time(s) (%s) - in"
                                " export preview nothing replays unless a request names it"
                                % (bracket["code"], bracket["replay"], json.dumps(bracket["delta"])))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_named_reading_is_bit_for_bit_the_same_across_a_command_that_changed_nothing(self):
        print("[T107] the named reading before the command: %s" % json.dumps(self.named_before))
        print("[T107] the named reading after the command:  %s" % json.dumps(self.named_after))
        problems = kept_problems("the named reading", self.named_before, self.named_after,
                                 APPEARANCE_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))
        self.assertEqual(int(self.named_after.get("upload_frame")), CURSOR_WALK[0],
                         "the named read answered another frame than the one the cursor stands on:"
                         " %s" % json.dumps(self.named_after))
        self.assertGreater(int(self.named_after.get("upload_vertices") or 0), 0,
                           "the named read answered a batch with no vertex in it: %s"
                           % json.dumps(self.named_after))
        self.assertGreater(int(self.named_after.get("upload_indices") or 0), 0,
                           "the named read answered a batch with no index in it: %s"
                           % json.dumps(self.named_after))

    def test_the_window_keeps_the_frame_and_its_reading_over_two_commands_that_changed_nothing(self):
        report = self.probe
        self.assertEqual(report["returncode"], 0,
                         "the window probe did not conclude: %s" % fold(report["text"]))
        standing = report["physics"].get(2) or {}
        self.assertEqual(int((report["steps"].get(2) or {}).get("upload_frame", -1)), 5,
                         "the op that stood on frame 5 did not upload that frame: %s"
                         % json.dumps(report["steps"].get(2)))
        problems = []
        for index, op in ((3, PROBE_ORDINARY_OPS[0]), (4, PROBE_ORDINARY_OPS[1])):
            step = report["steps"].get(index) or {}
            world = report["physics"].get(index) or {}
            problems += kept_problems("the window op %r" % op, standing, world, WORLD_CELLS)
            problems += kept_problems("the window op %r" % op, report["steps"].get(2) or {}, step,
                                      UPLOAD_CELLS)
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_delivery_path_still_bakes_the_whole_range_with_its_own_world(self):
        problems = bake_problems("the command line bake", self.bake)
        self.assertEqual(problems, [], "\n".join(problems))
        for product in self.bake.get("outputs") or []:
            self.assertTrue(product.get("bytes") or 0,
                            "the bake wrote an empty product: %s" % json.dumps(product))

    def test_moving_the_cursor_and_watching_the_world_move_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数喂给"挪游标也跑世界"的那一份读数必须红，并点名是哪几格。
        cursor, _named = self.walk[1]
        control = cursor_problems("moving the cursor to frame %d" % FAR_FRAME, cursor["before"], cursor)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        moved = dict(cursor)
        moved["delta"] = {REPLAY_PHASE: {CALLS_KEY: 2}}
        moved[WORLD_CELL] = FAR_FRAME
        problems = cursor_problems("moving the cursor to frame %d" % FAR_FRAME, cursor["before"], moved)
        self.assertTrue(problems, "a cursor move that ran the world and answered the world's frame is"
                                  " still judged as fine => this criterion spins on nothing")
        self.assertIn(WORLD_CELL, "\n".join(problems))
        self.assertIn("replay", "\n".join(problems))
        #   同一个目标帧那两笔账的那条闸也要能红。
        problems = segment_problems("the second visit", 1000.0, 1000.0, SEGMENT_RATIO)
        self.assertTrue(problems, "a catch-up that costs as much as the whole range is still judged as"
                                  " fine => that criterion spins on nothing")

    def test_a_cursor_move_that_answers_the_worlds_frame_turns_the_named_criterion_red(self):
        #   反证臂（那条形状）：喂给"点名没跑世界 / 答的不是你站的那一帧"的那一份读数必须红。
        _cursor, named = self.walk[1]
        merged = dict(named)
        merged.update(named.get("cells") or {})
        control = named_run_problems("naming the appearance at frame %d" % FAR_FRAME, merged)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stale = dict(merged)
        stale["replay"] = 0
        stale[WORLD_CELL] = CURSOR_WALK[1] - 1
        problems = named_run_problems("naming the appearance at frame %d" % FAR_FRAME, stale)
        self.assertTrue(problems, "a named read that ran nothing and answered another world frame is"
                                  " still judged as fine => that criterion spins on nothing")
        self.assertIn("replay", "\n".join(problems))


if __name__ == "__main__":
    unittest.main(verbosity=2)
