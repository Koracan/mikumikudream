#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 第二条判据读的是时间视图自己报的可见区间末尾（time_view 读数的 end_frame），
#   那一格只在真窗口里存在，所以本模块在 tests/window_ledger.py 的 WINDOW_HOST_REASONS 与
#   WINDOW_COLD_START_BUDGETS 里各有一笔（一次启动）。
"""票 10：写回缝不再拿派生的末尾当门槛，一个更远的键让末尾跟着长。

判的是四条读数的外面：控制口上 motion_set_key / motion_set_morph_key / set_controller_value 的退出码与答案、
会话自己的 state 读数（end_frame）、时间视图读数的可见区间末尾、以及存盘之后盘上那份工程里这一份动作的最大
键帧。期望值来自资产（tests/fixture_bytes.py 自己算 chain-hang.vmd 的最大键帧）与票面（荒唐值上界的量级），
不来自被测实现。

一、末尾 60 的动作上落帧 100 的键：写入成功，state 的 end_frame 从 60 变成 100，存盘的工程里最大键帧是 100。
二、时间视图的可见区间末尾跟着从 60 长到 100（窗口读数，一扇 offscreen 窗口跑一整串）。
三、负帧仍按名拒绝（正控）：答案点名那一帧，末尾不动，盘上的工程不因为这个调用多出一个键。
四、荒唐帧按名拒绝，并且说的是"这个模型坏了"而不是"动作太长"：答案点名那一帧、点名模型坏了、
   不把责任推给动作的长度；末尾不动。
五、四个写回入口一致：骨键、形态键、控制器值三条从外面各撑长一次末尾（各自一条新会话）；
   IK 开关没有产品入口，本模块判不了（见"判不了什么"）。
六、反证：判据自己能被改坏的读数判红（把成功之后读到的末尾换回 60，第一条那条判词必红）；
   产品级的同一条反证是把"帧不许超过末尾"加回去再跑，原始输出贴在票的 Comments 里。

判不了什么：
- IK 开关（set_ik_switch）没有算子：它唯一的调用者是会话的 collapse_controllers，而那条路只在动作
  区间之内问它（恢复记录落在末尾之外时它自己跳过不写），所以"用一个 IK 开关把末尾撑长"从产品外面问不到。
  本票把四条写回路径写成同一处判定（同一份上界、同一段拒绝文字），但这一格本模块判不了。
- 荒唐值上界那个具体数字（票面点名 1000000）本身判不了：本模块用一个比任何可能的上界都远的帧
  （2000000000）判"远到没有真实动作碰得到的一帧按名拒绝"，不把那个常数钉死在判据里。
- 时长：本模块不取钟、不判快慢；一次写入花了多久不在判据里。
- 写入之后"世界"那一侧的姿态：本模块判的是末尾与盘上的键，不判求值出来的姿态（既有模块判那一条）。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import fixture_bytes as fb  # noqa: E402
import tmp_root  # noqa: E402
from door_support import door, door_script  # noqa: E402
from test_13_gui_shell import gui_environment  # noqa: E402
from windowless_host_support import PortOnAHostWithNoWindow  # noqa: E402
from control_port_support import run_code  # noqa: E402


def run_operator(port, name, params=None):
    named = "".join(", %s=%r" % (key, str(value)) for key, value in sorted((params or {}).items()))
    answer = run_code(port.port, "import mmdm\n"
                            "try:\n"
                            "    result['answer'] = mmdm.invoke_operator(%r%s)\n"
                            "except Exception as exc:\n"
                            "    code = getattr(exc, 'exit_code', 1)\n"
                            "    lines = list((getattr(exc, 'result', None) or {}).get('log') or [])\n"
                            "    result.update(ok=False, exit_code=code, refused=code == 2, log=lines, text=str(exc),\n"
                            "                  refusal=str(exc), exception=type(exc).__name__)\n" % (name, named))
    seen = answer.get("result") or {}
    if "answer" in seen:
        ran = dict(seen["answer"])
        ran["text"] = "\n".join(ran.get("log") or [])
        ran["exit_code"] = 0
        ran["refused"] = False
        return ran
    seen.setdefault("exit_code", 1)
    seen.setdefault("refused", False)
    if seen.get("log"):
        seen["text"] = "\n".join(seen["log"])
    seen.setdefault("text", answer.get("message") or "")
    return seen


TMP = tmp_root.tmp_dir("t269-a-key-extends-the-span")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
BONE = "全ての親"
MORPH = "テスト押上"
CONTROLLER = "arm.ik.target"
CONTROLLER_PARENT = "上半身"
CONTROLLER_REST = [0.0, 9.0, 3.0]
#: 落在末尾（这份 VMD 的最大键帧）之外的帧。
BEYOND = 100
#: 票面点名的荒唐值上界是 1000000；这一臂用一个比任何可能的上界都远的帧。
ABSURD = 2000000000
WRITTEN_POSITION = (1.0, 2.0, 3.0)

INJECTIONS = ()

WINDOW_SCRIPT = '''
import json
import mmdm


def say(tag, payload):
    print(tag + " " + json.dumps(payload, ensure_ascii=False, sort_keys=True))


def state():
    return mmdm.invoke_operator("state")["data"]


def view():
    return mmdm.invoke_operator("time_view")["data"]


@DOOR@
mmdm.invoke_operator("time_display", filter="all")
say("STATE before", state())
say("VIEW before", view())
mmdm.invoke_operator("set_controller_value", name=@BONE@, frame=@FRAME@, position="1,2,3")
say("STATE after", state())
say("VIEW after", view())
'''

TAG = re.compile(r"^(?P<tag>[A-Z][A-Z ]*[A-Z]) (?P<name>\S+) (?P<json>\{.*\})$")


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, document):
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False)
    return path


def fold(text, limit=1600):
    return " / ".join(line.strip() for line in (text or "").splitlines() if line.strip())[:limit]


def the_assets_largest_key_frame(path):
    """这份 VMD 写下的最大帧（骨 / 形态 / IK / 相机）：期望值的来源是资产自己的字节。"""
    document = fb.vmd(read_bytes(path))
    frames = [key["frame"] for key in document["bone_keys"]]
    frames += [key["frame"] for key in document["morph_keys"]]
    frames += [key["frame"] for key in document["ik_keys"]]
    frames += list(document["camera_keys"])
    return max(frames) if frames else 0


def the_motions_largest_key_frame(path):
    """盘上工程里这份动作自己的最大键帧（四条轨道都算：控制器键也是它的键）。"""
    motion = read_json(path)["scene"]["models"][0]["motion"]
    frames = []
    for kind in ("bone_tracks", "morph_tracks", "ik_tracks", "controller_tracks"):
        for track in motion.get(kind) or []:
            frames += [key["frame"] for key in track.get("keys") or []]
    return max(frames) if frames else 0


def the_keys_at(path, kind, name, frame):
    """盘上工程里某一条轨道在某一帧上的键（没有就是空列表）。"""
    motion = read_json(path)["scene"]["models"][0]["motion"]
    for track in motion.get(kind) or []:
        if track.get("name") != name:
            continue
        return [key for key in track.get("keys") or [] if key.get("frame") == frame]
    return []


class AWindowlessSession(object):
    """一台不链 Qt 的宿主上的一次会话；每条判据自己开一条，读它自己的那几格。"""

    def __init__(self, label):
        self.port = PortOnAHostWithNoWindow("t269-" + label)
        self.port.__enter__()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.port.close()
        return False

    def ask(self, operator, **params):
        return run_operator(self.port, operator, params)

    def ran(self, operator, what, **params):
        answer = self.ask(operator, **params)
        if not answer.get("ok") or answer.get("exit_code") != 0:
            raise AssertionError("%s was refused (exit_code=%r): %s"
                                 % (what, answer.get("exit_code"), fold(answer.get("text"))))
        return answer

    def state(self):
        answer = self.ran("state", "the state reading")
        return answer["data"]

    def save(self, name):
        path = work(name + ".project.json")
        self.ran("save_project", "saving the session to %s" % path, path=path)
        if not os.path.isfile(path):
            raise AssertionError("save_project said ok and wrote no file at %r" % path)
        return path


def open_the_fixtures(session):
    for operator, params in door(MODEL, MOTION):
        session.ran(operator, "opening the session through %s" % operator, **params)


class TheEndFollowsTheKeyTest(unittest.TestCase):
    """第一条：把键落在末尾之外，末尾跟着长；盘上的工程里那一个键真的在 100。"""

    @classmethod
    def setUpClass(cls):
        cls.assets_end = the_assets_largest_key_frame(MOTION)
        if cls.assets_end != 60:
            raise AssertionError("the fixture %s ends at %d: this module's premise (a 60 frame motion) does not hold"
                                 % (MOTION, cls.assets_end))

    def test_a_key_beyond_the_end_grows_the_end(self):
        with AWindowlessSession("grow") as session:
            open_the_fixtures(session)
            before = session.state()
            self.assertEqual(before.get("end_frame"), self.assets_end,
                             "the state reading reports end_frame=%r before any edit, and the asset's largest key"
                             " frame is %d: %s" % (before.get("end_frame"), self.assets_end, fold(json.dumps(before))))
            session.ran("motion_set_key", "the key at frame %d" % BEYOND, bone=BONE, frame=BEYOND,
                        translation="1,2,3")
            after = session.state()
            self.assertEqual(after.get("end_frame"), BEYOND,
                             "after a key was written at frame %d the state reading reports end_frame=%r: the motion's"
                             " end is derived from its keys and has to follow them"
                             % (BEYOND, after.get("end_frame")))
            saved = session.save("grew")
        self.assertEqual(the_motions_largest_key_frame(saved), BEYOND,
                         "盘上工程里这份动作的最大键帧是 %d，而这一次写的是帧 %d"
                         % (the_motions_largest_key_frame(saved), BEYOND))
        keys = the_keys_at(saved, "bone_tracks", BONE, BEYOND)
        self.assertEqual(len(keys), 1,
                         "盘上工程里 %r 在帧 %d 上有 %d 个键：这一次写入没有落到文档里" % (BONE, BEYOND, len(keys)))
        self.assertEqual([float(value) for value in keys[0]["translation"]], list(WRITTEN_POSITION),
                         "盘上那一个键的平移是 %r，写的是 %r" % (keys[0]["translation"], list(WRITTEN_POSITION)))


class TheTimeViewFollowsTheEndTest(unittest.TestCase):
    """第二条：时间视图报出来的可见区间末尾跟着长到 100。"""

    @classmethod
    def setUpClass(cls):
        environment = gui_environment()
        env = dict(os.environ)
        env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
        env["QT_QPA_PLATFORM"] = "offscreen"
        for name in INJECTIONS:
            env.pop(name, None)
        body = (WINDOW_SCRIPT.replace("@DOOR@", door_script(MODEL, MOTION))
                .replace("@BONE@", repr(BONE)).replace("@FRAME@", repr(BEYOND)))
        os.makedirs(TMP, exist_ok=True)
        script = os.path.join(TMP, "a-key-extends-the-span.py")
        with open(script, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(body)
        cls.proc = subprocess.run([environment.exe, "python", "--profile", "none", "--script", script],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                                  cwd=ROOT)

    def readings(self, tag, name):
        for line in (self.proc.stdout or "").splitlines():
            match = TAG.match(line.strip())
            if match is not None and match.group("tag") == tag and match.group("name") == name:
                return json.loads(match.group("json"))
        raise AssertionError("窗口那一跑没有印出 %s %s（rc=%s）：%s"
                             % (tag, name, self.proc.returncode, fold((self.proc.stdout or "") +
                                                                     (self.proc.stderr or ""))))

    def test_the_time_views_visible_interval_ends_at_100(self):
        self.assertEqual(self.proc.returncode, 0,
                         "窗口那一跑的 Python 退出了 rc=%s：%s"
                         % (self.proc.returncode, fold((self.proc.stdout or "") + (self.proc.stderr or ""))))
        view_before = self.readings("VIEW", "before")
        self.assertEqual(view_before.get("has_session"), 1, "%r" % (view_before,))
        self.assertEqual(view_before.get("end_frame"), 60,
                         "时间视图在写之前报的可见区间末尾是 %r，资产的最大键帧是 60：%r"
                         % (view_before.get("end_frame"), view_before))
        state_after = self.readings("STATE", "after")
        self.assertEqual(state_after.get("end_frame"), BEYOND,
                         "写入之后会话自己报 end_frame=%r，这一次写的是帧 %d"
                         % (state_after.get("end_frame"), BEYOND))
        view_after = self.readings("VIEW", "after")
        self.assertEqual(view_after.get("end_frame"), BEYOND,
                         "时间视图报的可见区间末尾是 %r，而会话的末尾已经是 %d：刻度没有跟着长"
                         % (view_after.get("end_frame"), BEYOND))
        self.assertEqual(view_after.get("start_frame"), 0,
                         "时间视图的可见区间起点被这一次写入挪到了 %r" % (view_after.get("start_frame"),))


class TheRefusedFramesTest(unittest.TestCase):
    """第三、四条：负帧与荒唐帧都按名拒绝，说的是哪一种坏，末尾一格不动。"""

    @classmethod
    def setUpClass(cls):
        cls.assets_end = the_assets_largest_key_frame(MOTION)

    def refused(self, answer, what):
        if answer.get("ok") or answer.get("exit_code") == 0:
            raise AssertionError("%s was accepted (exit_code=%r): a frame that cannot be a key has to be refused"
                                 % (what, answer.get("exit_code")))
        return fold(answer.get("text") or answer.get("refusal"))

    def test_a_negative_frame_is_refused_by_name(self):
        with AWindowlessSession("negative") as session:
            open_the_fixtures(session)
            answer = session.ask("set_controller_value", name=BONE, frame=-1, position="1,2,3")
            said = self.refused(answer, "the frame -1")
            self.assertIn("-1", said, "拒绝里没有点名那一帧：%s" % said)
            after = session.state()
            self.assertEqual(after.get("end_frame"), self.assets_end,
                             "一次被拒绝的负帧把末尾挪到了 %r" % (after.get("end_frame"),))
            saved = session.save("negative")

        self.assertEqual(the_motions_largest_key_frame(saved), self.assets_end,
                         "盘上工程里这份动作的最大键帧是 %d，一次被拒绝的负帧不该多出一个键"
                         % the_motions_largest_key_frame(saved))

    def test_an_absurd_frame_is_refused_and_blames_the_model(self):
        with AWindowlessSession("absurd") as session:
            open_the_fixtures(session)
            answer = session.ask("motion_set_key", bone=BONE, frame=ABSURD, translation="1,2,3")
            said = self.refused(answer, "the frame %d" % ABSURD)
            self.assertIn(str(ABSURD), said, "拒绝里没有点名那一帧：%s" % said)
            blame = said.lower()
            self.assertIn("model", blame,
                          "拒绝没有说这是模型/输入坏了，它说的是别的东西：%s" % said)
            self.assertIn("broken", blame,
                          "拒绝没有说这是模型坏了（'broken'）：%s" % said)
            self.assertNotIn("too long", blame,
                             "拒绝把责任推给了动作的长度（'too long'），而末尾是派生的：%s" % said)
            after = session.state()
            self.assertEqual(after.get("end_frame"), self.assets_end,
                             "一次被拒绝的荒唐帧把末尾挪到了 %r" % (after.get("end_frame"),))
            saved = session.save("absurd")

        self.assertEqual(the_motions_largest_key_frame(saved), self.assets_end,
                         "盘上工程里这份动作的最大键帧是 %d，一次被拒绝的荒唐帧不该多出一个键"
                         % the_motions_largest_key_frame(saved))


def a_project_with_a_controller(name):
    """产品自己存下来的一份工程，只把那条非骨控制器轨道写进这段动作里（期望值来自票面与资产）。"""
    with AWindowlessSession("base") as session:
        open_the_fixtures(session)
        base = session.save(name + "-base")
    document = read_json(base)
    document["scene"]["models"][0]["motion"]["controller_tracks"] = [
        {"name": CONTROLLER, "parent_bone": CONTROLLER_PARENT, "rest": CONTROLLER_REST, "keys": []},
    ]
    return write_json(work(name + ".project.json"), document)


class TheFourEntryPointsTest(unittest.TestCase):
    """第五条：骨键、形态键、控制器值各自把末尾撑长（IK 开关没有产品入口，见"判不了什么"）。"""

    @classmethod
    def setUpClass(cls):
        cls.assets_end = the_assets_largest_key_frame(MOTION)
        cls.controller_project = a_project_with_a_controller("controller")

    def grows(self, label, operator, what, saved_kind, saved_name, project=None, **params):
        with AWindowlessSession(label) as session:
            if project is None:
                open_the_fixtures(session)
            else:
                session.ran("open_project", "opening %s" % project, path=project)
            before = session.state()
            self.assertEqual(before.get("end_frame"), self.assets_end,
                             "%s: 写之前的末尾是 %r，资产的最大键帧是 %d"
                             % (what, before.get("end_frame"), self.assets_end))
            session.ran(operator, what, **params)
            after = session.state()
            self.assertEqual(after.get("end_frame"), BEYOND,
                             "%s: 写入之后会话报 end_frame=%r，写的是帧 %d"
                             % (what, after.get("end_frame"), BEYOND))
            saved = session.save(label)
        self.assertEqual(the_motions_largest_key_frame(saved), BEYOND,
                         "%s: 盘上工程里这份动作的最大键帧是 %d，写的是帧 %d"
                         % (what, the_motions_largest_key_frame(saved), BEYOND))
        self.assertEqual(len(the_keys_at(saved, saved_kind, saved_name, BEYOND)), 1,
                         "%s: 盘上 %r 在帧 %d 上没有那一个键" % (what, saved_name, BEYOND))

    def test_the_bone_key_grows_the_end(self):
        self.grows("bone-key", "motion_set_key", "the bone key at frame %d" % BEYOND, "bone_tracks", BONE,
                   bone=BONE, frame=BEYOND, translation="1,2,3")

    def test_the_morph_key_grows_the_end(self):
        self.grows("morph-key", "motion_set_morph_key", "the morph key at frame %d" % BEYOND, "morph_tracks", MORPH,
                   morph=MORPH, frame=BEYOND, weight=0.5)

    def test_the_controller_value_grows_the_end(self):
        self.grows("controller-value", "set_controller_value", "the controller value at frame %d" % BEYOND,
                   "controller_tracks", CONTROLLER, project=self.controller_project,
                   name=CONTROLLER, frame=BEYOND, position="0.5,1,-2")


class TheCriterionCanGoRedTest(unittest.TestCase):
    """反证：判据自己能被改坏的读数判红（产品级的那一条是把"帧不许超过末尾"加回去，见票）。"""

    def test_a_doctored_end_is_caught(self):
        with AWindowlessSession("doctored") as session:
            open_the_fixtures(session)
            session.ran("motion_set_key", "the key at frame %d" % BEYOND, bone=BONE, frame=BEYOND,
                        translation="1,2,3")
            reading = session.state()
            self.assertEqual(reading.get("end_frame"), BEYOND, "%r" % (reading,))
            doctored = dict(reading)
            doctored["end_frame"] = 60
            with self.assertRaises(AssertionError):
                self.assertEqual(doctored.get("end_frame"), reading.get("end_frame"),
                                 "the reading's end frame is not what this criterion reads")


if __name__ == "__main__":
    unittest.main()
