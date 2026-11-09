#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（三次：一次只读那颗骨头的像素，一次点手柄拖拽 + 回车落笔 + 空处按下，
#   一次 G / R / 回车 / Esc / 模态里的一次左键），所以它在 tests/window_ledger.py 的
#   WINDOW_COLD_START_BUDGETS 里有一笔预算。手按的那一路（第七条）落在第二次那一扇窗口上：它跑完脚本之后
#   把几次真实的指针事件交给同一个控件，所以这一步不新起窗口。
"""视口自己拿指针与按键：点手柄能拖，松手不落笔，回车才写键；G / R 起一条模态拖拽，Esc 一个字节都不写。

判的是真窗口（python）里控件自己那条鼠标 / 键盘路：探针把一次按下 / 移动 / 松开真的交给
mmdm_viewport 控件，把一次按键真的发给它。[GIZMO] 行报的是那一次跑里编辑数据的内容摘要，[STEP] 行报
的是那一次的命令、状态与记账。每一条都是同一次跑内两臂之差，不与任何存盘基线比。

一、点在手柄上按下、拖 20 像素、松开：这三步编辑数据摘要一个字节都不动，edit_attempted=0；紧跟着
   按回车那一臂才写：edit_wrote=1、摘要变了，写的是一整份姿态（平移与旋转两格都是 1）。
二、反证：同一份样机、同一次跑，点在没有手柄也没有骨头的地方：摘要一个字节都不动，edit_attempted=0
   - 这条把"手柄没点中却写了东西"与"点哪儿都写"两种坏读数都点名。
三、G：按 G 起一条平移模态拖拽，指针移动 20 像素，回车确认：摘要变了、edit_wrote=1。
四、R：同一份会话里按 R 起一条旋转模态，回车确认：摘要又变一次。
五、Esc：按 G、移动指针，再按 Esc：摘要停在 Esc 之前那一份（丢弃就是什么都不写）。
六、模态拖拽里的一次左键不再是确认：按 G、移动指针、在视口里左键按一下 —— 摘要不动、edit_attempted=0
   （候选姿态还在会话里：写它的是回车，不是这一下）。
七、手按的那一路：探针把七次真实的指针事件（骨头上按下、再按一次抓手柄、拖一格、松开，中间键上按下 /
   转一格 / 松开）交给视口控件，一个算子名字都不点。每一次都是一条调用（监听者说 calls=1），且那一条
   就是这一步该走的那条输入算子（左键三步是手柄那一路、中间键三步是导航那一路）。
   画面那一半判两处，两处都是"有人点名"：
   一是脚本那一面 —— 按下与拖动两步之后视口手里还是同一批、装配出来的摘要也没有第二份，而紧接着点名的
   那一条 beat_viewport 换了一批，控件拿着它，且它站的姿态就是这次拖动留下的那一份（同一条读数把骨骼像素挪了
   20 像素）；
   二是真事件那一面（第八条）—— 那七次事件之后控件手里那一张就是这些输入留下的那一版（事件开始时它
   手里那一张是脚本那条 beat_viewport 交下去的），器械在事件全部交完之后**经口**点名一条 beat_viewport（与脚本里写一条
   mmdm.invoke_operator("beat_viewport") 同一个入口，不是背着谁踢一拍），那一条有自己的
   [STEP] / [VIEWPORT] / [PIXELS] 行，控件手里那一批不是这些输入之前那一批，而它装的姿态就是这些输入
   留下的那一份（指针又拖了一格，骨骼像素又挪了一格）。输入自己不取画面这一句在这里判不了：探针那一行
   只印控件手里那一批（换它只有交接一条路），而常驻拍那一口钟在探针自己跑事件循环时照走。
   反证在同一个判据里：把读数里的这几格改一处（一次输入变成两条调用、走错算子、相位错了、拖动那一步
   自己取了画面、beat_viewport 什么都没交、beat_viewport 取的是另一个姿态、事件开始时控件手里是空的、beat_viewport 交的字节还是
   这些输入之前那一版），同一个判定函数必须叫。

射程：这条绿说的是"窗口里那条指针路与键盘路接上了会话，点手柄 / 回车 / G / R / Esc 都真的走状态机，
写进去的是编辑数据；手按的每一步都是那几条输入算子的一次调用；这些输入一条拍都不踢，画面由常驻拍那一口钟
或点名 beat_viewport 的那一处取，交到控件手里的是这些输入留下的结果"。它不判拖拽过程里
每一拍的上传账（那是 test_192 的射程，真窗口上每格一条上传记录），不判空格那类开关，也不判候选姿态的
清空口（test_201 的射程）。

跑过的注入（各改一处、重编、跑本模块，跑完改回去）：

* 视口不再把一次真实的按下交出去（控件自己什么也不做）⇒ 第七条红：真鼠标那一步"became 0 operator call(s)"。
* 视口把一条拖拽里的移动自己做完、不交出去 ⇒ 第七条红：那个 move 那一步 "became 0 operator call(s)"。
* 拖动那一格交出去但落点不动（gizmo_->move 收到的是 0,0）⇒ 第七条红："the picture does not follow the
  drag"（调用是有的，画面没跟着走）。
* 把器械在事件之后点名的那条 beat_viewport 注释掉 ⇒ 第八条红：它点名的那两步不印了，那一跑的骨骼像素读数缺一条，
  判词就点名缺的那一条（"one of the two bone pixel readings ... is missing or refused"，这句话在判据里，不在产品里）。
* 把器械点名的那两步挪到事件**之前** ⇒ 这一跑的行号整体错位：探针按脚本长度给那两步编号，判据取不到它们，
  第八条红在"这一跑没有那一步的读数"上（另外那一次的骨骼像素还因为选择已被空处按下清掉而具名拒绝）。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

from door_support import door  # noqa: E402
from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from test_62_viewport_timeline_binding import viewports  # noqa: E402

import tmp_root

TMP = tmp_root.tmp_dir("t160-viewport-pointer-and-keys")

MODEL = "assets/fixtures/single-joint-pendulum.pmx"
BONE = 1
EMPTY_PIXEL = (20.0, 20.0)
DRAG_PIXELS = 20.0

INJECTIONS = ("MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_RHI_BACKEND")

# [STEP] 里那一格是"这一次输入怎么写的"：--op 那条路交一个动词串，脚本那条路交算子名加参数（可能带空格）。
STEP = re.compile(r"^\[STEP\] window op (?P<index>\d+) (?P<op>.+?) ok=(?P<ok>[01]) status=(?P<status>\S+) "
                  r"action=(?P<action>\S+) command=(?P<command>\S+)")
GIZMO = re.compile(r"^\[GIZMO\] window op (?P<index>\d+) gizmo_digest=(?P<digest>\S+) .*?"
                   r"edit_attempted=(?P<attempted>[01]) edit_wrote=(?P<wrote>[01]) "
                   r"edit_operator=(?P<operator>\S+) edit_translation=(?P<translation>[01]) "
                   r"edit_rotation=(?P<rotation>[01])")
PIXEL_OF = re.compile(r"^\[PIXEL-OF\] window op (?P<index>\d+) ok=(?P<ok>[01]) bone=(?P<bone>-?\d+) "
                      r".*?pixel=\((?P<px>[-0-9.]+),(?P<py>[-0-9.]+)\)")
#   手按的那一路：探针把一次真实的指针事件交给视口控件（不是算子），答案由口上说这一次输入做成了几条调用。
POINTER = re.compile(r"^\[POINTER\] window pointer (?P<index>\d+) sent=(?P<sent>\S+) calls=(?P<calls>\d+) "
                     r"name=(?P<name>\S+) params=(?P<params>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
                     r"uploads=(?P<uploads>\d+) scene=(?P<scene>\S+) drag_under_way=(?P<drag_under_way>[01])$")

#   转视角的那一次：中间键在视口的中间按下、拖、松开（导航那一路，与手柄那一路同一批算子里的另一条）。
NAVIGATION_PIXEL = (300.0, 250.0)

LAUNCHES = {}
SCRIPTS = {}


def call(the_operator, **params):
    """脚本里一条算子调用的实参：算子名加参数，参数照声明点名。"""
    return ", ".join(["%r" % the_operator] + ["%s=%r" % (key, value) for key, value in sorted(params.items())])


def opened(model):
    """The door as this module's script lines: an empty project, then the model appended to the pool."""
    return [call(name, **params) for name, params in door(model)]


def pixel(value):
    """像素取到十分之一：这是输入侧的取整，不参与任何判定 —— 探针印的是 9 位有效数字（pixel=(349,474.15036)），
    取整只把按下的点挪不到 0.05 px，而按下的点就是 pivot 自己（手柄线段的起点）。"""
    return float("%.1f" % value)


def script_file(ops):
    """同一串调用落同一份脚本：同一条命令行因此还能共用一个窗口（预算那头也不动）。"""
    key = tuple(ops)
    path = SCRIPTS.get(key)
    if path is None:
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        path = os.path.join(TMP, "script-%d-%02d.py" % (os.getpid(), len(SCRIPTS)))
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import mmdm\n" + "".join("mmdm.invoke_operator(%s)\n" % op for op in ops))
        SCRIPTS[key] = path
    return path


def run_probe(name, ops, pointers=()):
    if name in LAUNCHES:
        return LAUNCHES[name]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for injection in INJECTIONS:
        env.pop(injection, None)
    argv = [environment.exe, "python", "--script", script_file(ops)]
    for handed_over in pointers:
        argv += ["--pointer", handed_over]
    proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env, cwd=ROOT)
    blob = text_of(proc)
    steps, gizmos, bones, handed = {}, {}, {}, {}
    for line in blob.splitlines():
        step = STEP.match(line)
        if step is not None:
            steps[int(step.group("index"))] = step.groupdict()
            continue
        gizmo = GIZMO.match(line)
        if gizmo is not None:
            gizmos[int(gizmo.group("index"))] = gizmo.groupdict()
            continue
        pixel = PIXEL_OF.match(line)
        if pixel is not None:
            bones[int(pixel.group("index"))] = pixel.groupdict()
            continue
        pointer = POINTER.match(line)
        if pointer is not None:
            handed[int(pointer.group("index"))] = pointer.groupdict()
    LAUNCHES[name] = {"proc": proc, "blob": blob, "steps": steps, "gizmos": gizmos, "bone_pixels": bones,
                      "pointers": handed, "views": viewports(proc)}
    return LAUNCHES[name]


def pivot_pixel():
    run = run_probe("pivot", opened(MODEL) + [call("select_bone", index=BONE),
                                              call("pixel_of", bone=BONE)])
    assert run["proc"].returncode == 0, run["blob"][-4000:]
    reading = run["bone_pixels"].get(3)
    if reading is None:
        raise AssertionError("the 4th op (pixel-of) has no [PIXEL-OF] line:\n%s" % run["blob"][-4000:])
    if reading["ok"] != "1":
        raise AssertionError("the pivot pixel of bone %d was refused:\n%s" % (BONE, run["blob"][-4000:]))
    return float(reading["px"]), float(reading["py"])


#   拖动那一步之后点名一条 beat_viewport：探针不替谁取画面，要读"这一次拖动之后的那一张"的人自己点名。
#   每一步的序号在构造时就记下来（见 pointer_ops），判据只按名字取，不手算下标。
DRAG_PIXEL_TOLERANCE = 1.5  # 拖动 20 像素之后骨骼像素挪到哪儿：两个读数都取到十分之一像素
#   真事件那一半：指针拖的那 20 像素是屏幕上的位移，落在手柄自己那条轴上，所以同一个骨骼像素挪的是那一段在
#   这个画法下的长度，不是 20.0 本身（今天量到 19.0）。这里要的是"整整一格"，不是它的分量。
EVENT_DRAG_TOLERANCE = 3.0


#   手按的那几下（脚本跑完之后交给视口控件）：在骨头上按下（拾取回那一根骨）、再按一次抓住手柄、
#   拖一格、松开，然后拿中间键转一格视角。每一步都是那台机器发出的一次指针事件，不是一次算子调用 ——
#   探针只按下与松开，这里一个算子名字都不点。
HANDLED_BY_HAND = 7


def the_handed_over_events(px, py):
    #   脚本文档那一串已经把这一根骨拖走了 DRAG_PIXELS（手柄跟着指针走），所以手势落在它现在站的那一格上。
    held, moved = pixel(px + DRAG_PIXELS), pixel(px + 2 * DRAG_PIXELS)
    return ("press:%.1f:%.1f:left" % (held, py),
            "press:%.1f:%.1f:left" % (held, py),
            "move:%.1f:%.1f:left" % (moved, py),
            "release:%.1f:%.1f:left" % (moved, py),
            "press:%.1f:%.1f:middle" % NAVIGATION_PIXEL,
            "move:%.1f:%.1f:middle" % (NAVIGATION_PIXEL[0] + DRAG_PIXELS, NAVIGATION_PIXEL[1]),
            "release:%.1f:%.1f:middle" % (NAVIGATION_PIXEL[0] + DRAG_PIXELS, NAVIGATION_PIXEL[1]))


#   每一次真实输入该走的那一条调用：(第几次, 算子名, 参数面上那一个相位)。
WANTED_CALLS = ((0, "gizmo_mouse", "phase=press"), (1, "gizmo_mouse", "phase=press"),
                (2, "gizmo_mouse", "phase=move"), (3, "gizmo_mouse", "phase=release"),
                (4, "view_mouse", "phase=press"), (5, "view_mouse", "phase=move"),
                (6, "view_mouse", "phase=release"))
#   手按的七次输入里"拖一格"是第几次（按下 / 再按一次抓手柄 / 拖一格 / 松开 / 中间键三步）。
DRAGGED = 2


def pointer_problems(handed):
    """手按的那七步：每一次恰好一条调用，走的是这一步该走的那一条输入算子。

    画面那一半在 the_events_take_no_picture_problems 里判。这一条只管"这一次输入是不是一条调用"。
    """
    if sorted(handed) != list(range(HANDLED_BY_HAND)):
        return ["the probe printed [POINTER] lines for %r of the %d real pointer events it handed over"
                % (sorted(handed), HANDLED_BY_HAND)]
    problems = []
    for index, name, phase in WANTED_CALLS:
        row = handed[index]
        if row["calls"] != "1":
            problems.append("the real pointer event %r became %s operator call(s), and every one of them is"
                            " exactly one" % (row["sent"], row["calls"]))
            continue
        if row["name"] != name:
            problems.append("the real pointer event %r went to the operator %r instead of %r"
                            % (row["sent"], row["name"], name))
        if phase not in row["params"]:
            problems.append("the real pointer event %r reached %s with %r, and this step is %r"
                            % (row["sent"], row["name"], row["params"], phase))
        if row["ok"] != "1":
            problems.append("the call of the real pointer event %r judged it no (%s)" % (row["sent"], row["status"]))
    return problems


def drag_picture_problems(at, views, bone_pixels):
    """这一次拖动自己一条拍都没踢；点名 beat_viewport 的那一步才换批，换到的是这次拖动留下的那一份姿态。

    两半都在这儿：一是拖动那一步之后手里那一批与账都还停在按下那一步（这一次调用没有取画面），二是
    beat_viewport 那一步换到的那一批不是手里那一批、控件之后真的拿着它，而且它站的姿态就是这次拖动留下的
    那一份 —— 拖动 20 像素之后，同一条读数把骨骼像素也挪了 20 像素。
    """
    problems = []
    for name in ("press", "move", "move_picture", "bone_pixel", "bone_pixel_after"):
        if at.get(name) is None or at[name] not in views:
            problems.append("the probe printed no [VIEWPORT] line for the step %r" % (name,))
    if problems:
        return problems
    press, move = views[at["press"]], views[at["move"]]
    picture = views[at["move_picture"]]
    if move["scene_upload"] != press["scene_upload"]:
        problems.append("the dragged frame handed the widget %s while it held %s: that call took a picture of its"
                        " own" % (move["scene_upload"], press["scene_upload"]))
    if move["conclusion_batch_sha256"] != press["conclusion_batch_sha256"]:
        problems.append("the dragged frame assembled a batch of its own (%s after the press, %s after the drag): a"
                        " picture is taken by the resident beat or by beat_viewport, not by an input"
                        % (press["conclusion_batch_sha256"], move["conclusion_batch_sha256"]))
    if picture["scene_upload"] == press["scene_upload"]:
        problems.append("the beat_viewport handed over the batch the widget already held (%s): the picture does not follow"
                        " the drag" % (picture["scene_upload"],))
    if picture["scene_upload"] != picture["conclusion_upload"]:
        problems.append("after the beat_viewport the widget holds %s while the batch that was assembled is %s: the widget"
                        " does not hold what the beat_viewport took" % (picture["scene_upload"], picture["conclusion_upload"]))
    if picture["conclusion_batch_sha256"] in ("-", press["conclusion_batch_sha256"]):
        problems.append("the beat_viewports' answer carries no content digest of its own (%s, against %s before the"
                        " drag): that call did not take a picture of this drag"
                        % (picture["conclusion_batch_sha256"], press["conclusion_batch_sha256"]))
    before, after = bone_pixels.get(at["bone_pixel"]), bone_pixels.get(at["bone_pixel_after"])
    if before is None or after is None or before["ok"] != "1" or after["ok"] != "1":
        problems.append("one of the two bone pixel readings is missing or refused, so where the drag put the bone"
                        " is unknown")
    else:
        moved = float(after["px"]) - float(before["px"])
        if abs(moved - DRAG_PIXELS) > DRAG_PIXEL_TOLERANCE:
            problems.append("the bone's pixel moved %.1f pixel(s) along x while the drag was %.1f: the picture the"
                            " beat_viewport took is not the pose this drag left" % (moved, DRAG_PIXELS))
    return problems


def pointer_ops(px, py):
    """这一臂的脚本与每一步的名字：拖动之后点名一条 beat_viewport，再读一次那颗骨头的像素。

    下标在构造时记下来（at），判据按名字取 —— 插一条 beat_viewport 不会让任何一条读数落错格。
    """
    ops, at = [], {}

    def add(name, op, picture=False):
        at[name] = len(ops)
        ops.append(op)
        if picture:
            at[name + "_picture"] = len(ops)
            ops.append(call("beat_viewport"))

    for index, op in enumerate(opened(MODEL)):
        add("door_%d" % index, op)
    add("select", call("select_bone", index=BONE))
    add("bone_pixel", call("pixel_of", bone=BONE))
    add("press", call("gizmo_mouse", phase="press", x=px, y=py))
    add("move", call("gizmo_mouse", phase="move", x=pixel(px + DRAG_PIXELS), y=py), picture=True)
    add("bone_pixel_after", call("pixel_of", bone=BONE))
    add("release", call("gizmo_mouse", phase="release", x=pixel(px + DRAG_PIXELS), y=py))
    add("return", call("viewport_key", key="return"))
    add("empty", call("gizmo_mouse", phase="press", x=pixel(EMPTY_PIXEL[0]), y=pixel(EMPTY_PIXEL[1])))
    return ops, at


def the_events_leave_their_picture_in_the_widget(at, views, handed, bone_pixels):
    """那七次真事件之后，控件手里那一张就是这些输入留下的那一版；器械之后经口点名的那一条 beat_viewport 之后仍在手里。

    这一条判不了"某一次输入自己装配了一张"：探针在每一次真事件那一行只印控件手里那一批（scene / uploads），
    装配而没有交接在那一行上是看不见的（它换 scene 只有交接一条路），而常驻拍那一口钟在探针自己跑事件循环
    时照走 —— 它换批是它的本事，不是输入取画面。判得住的是三件事：一是七次事件开始时控件手里有一张（脚本里
    那一条 beat_viewport 交下去的）；二是器械点名的那条 beat_viewport 之后控件手里的就是它装的这一批，而这一批不是事件之前
    那一批；三是它装的姿态就是这些输入留下的那一份 —— 指针又拖了一格，同一条读数把骨骼像素又挪了一格。
    """
    problems = []
    for name in ("empty", "picture_after_the_events", "bone_pixel_after", "bone_pixel_after_the_events"):
        if at.get(name) is None:
            problems.append("the step %r was not named when this run's script was built" % (name,))
    if problems:
        return problems
    held = handed[0]["scene"]
    if held == "-":
        problems.append("the seven real pointer events started with the widget holding nothing: the beat_viewport before"
                        " them handed no batch over, so 'the picture those inputs left' has nothing to be read in")
    picture = views[at["picture_after_the_events"]]
    if picture["scene_upload"] == "-":
        problems.append("after the beat_viewport the instrument named, the widget holds no picture at all")
    if picture["scene_upload"] != picture["conclusion_upload"]:
        problems.append("after that beat_viewport the widget holds %s while the batch that was assembled is %s: the widget"
                        " does not hold what that call took"
                        % (picture["scene_upload"], picture["conclusion_upload"]))
    if picture["conclusion_batch_sha256"] in ("-", views[at["empty"]]["conclusion_batch_sha256"]):
        problems.append("the batch those inputs left carries no content digest of its own (%s, against %s before"
                        " them): it took no picture of those inputs"
                        % (picture["conclusion_batch_sha256"], views[at["empty"]]["conclusion_batch_sha256"]))
    before, after = bone_pixels.get(at["bone_pixel_after"]), bone_pixels.get(at["bone_pixel_after_the_events"])
    if before is None or after is None or before["ok"] != "1" or after["ok"] != "1":
        problems.append("one of the two bone pixel readings around those inputs is missing or refused, so where they"
                        " left the bone is unknown")
    else:
        moved = ((float(after["px"]) - float(before["px"])) ** 2
                 + (float(after["py"]) - float(before["py"])) ** 2) ** 0.5
        if abs(moved - DRAG_PIXELS) > EVENT_DRAG_TOLERANCE:
            problems.append("the bone's pixel moved %.1f pixel(s) between the script's drag and the beat_viewport the"
                            " instrument named, while those inputs dragged it %.1f: the picture that beat_viewport took is"
                            " not the pose they left" % (moved, DRAG_PIXELS))
    return problems


def pointer_run():
    px, py = pivot_pixel()
    px, py = pixel(px), pixel(py)
    ops, at = pointer_ops(px, py)
    #   脚本跑完之后器械自己经口点名一条 beat_viewport，再读一次那颗骨头的像素：两步各有自己的事实行，序号接着脚本
    #   那几步往后数 —— 这里的两个名字就是构造时报出来的下标，判据不手算。
    at["picture_after_the_events"] = len(ops)
    at["bone_pixel_after_the_events"] = len(ops) + 1
    run = run_probe("pointer", ops, the_handed_over_events(px, py))
    run["at"] = at
    return run


#   键盘那一臂那几步的序号：G / 移动 / 回车 / R / 移动 / 回车 / G / 移动 / Esc / G / 移动 / 左键按下。
MODAL_G = 5
MODAL_MOVE = 6
MODAL_RETURN = 7
MODAL_R = 8
MODAL_R_MOVE = 9
MODAL_R_RETURN = 10
MODAL_ESCAPE_G = 11
MODAL_ESCAPE_MOVE = 12
MODAL_ESCAPE = 13
MODAL_CLICK_G = 14
MODAL_CLICK_MOVE = 15
MODAL_CLICK = 16


def key_run():
    px, py = pivot_pixel()
    px, py = pixel(px), pixel(py)
    ops = opened(MODEL) + [call("select_bone", index=BONE), call("pixel_of", bone=BONE),
                           call("gizmo_mouse", phase="press", x=px, y=py),
                           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px + DRAG_PIXELS), y=py),
           call("viewport_key", key="return"),
           call("viewport_key", key="r"),
           call("gizmo_mouse", phase="move", x=pixel(px + 10.0), y=pixel(py + 10.0)),
           call("viewport_key", key="return"),
           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px - DRAG_PIXELS), y=py),
           call("viewport_key", key="escape"),
           call("viewport_key", key="g"),
           call("gizmo_mouse", phase="move", x=pixel(px - DRAG_PIXELS), y=pixel(py - DRAG_PIXELS)),
           call("gizmo_mouse", phase="press", x=px, y=py)]
    return run_probe("keys", ops)


class TheViewportTakesThePointerAndTheKeys(unittest.TestCase):
    def test_A_a_drag_on_a_handle_holds_a_candidate_and_the_return_writes_it(self):
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        at = run["at"]
        before = run["gizmos"][at["bone_pixel"]]["digest"]
        grabbed = run["gizmos"][at["press"]]
        self.assertEqual(grabbed["attempted"], "0", "pressing a handle must not write anything yet")
        self.assertEqual(grabbed["digest"], before, "the press alone changed the edit data")
        moved = run["gizmos"][at["move"]]
        self.assertEqual(moved["attempted"], "0", "a dragged frame reached the write-back")
        released = run["gizmos"][at["release"]]
        self.assertEqual(released["attempted"], "0",
                         "the release of a handle drag reached the write-back: a release only ends the drag, the"
                         " candidate pose stays in the session")
        self.assertEqual(released["digest"], before,
                         "the release of a handle drag changed the edit data: %s -> %s"
                         % (before[:12], released["digest"][:12]))
        written = run["gizmos"][at["return"]]
        self.assertEqual(written["attempted"], "1", "the Return after the drag never reached the write-back")
        self.assertEqual(written["wrote"], "1", "the Return after the drag wrote no key")
        self.assertEqual(written["translation"], "1", "Return wrote something without a translation")
        self.assertEqual(written["rotation"], "1", "Return wrote something without a rotation")
        self.assertNotEqual(written["digest"], before,
                            "the edit data digest did not move: the candidate pose was never written")
        print("[t160] A: press/move/release left the digest at %s; Return wrote %s (edit %s)"
              % (before[:12], written["digest"][:12], written["operator"]))

    def test_B_a_press_away_from_the_handles_writes_nothing(self):
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        at = run["at"]
        written = run["gizmos"][at["return"]]
        empty = run["gizmos"][at["empty"]]
        self.assertEqual(empty["attempted"], "0", "a press on empty pixels reached the write-back")
        self.assertEqual(empty["wrote"], "0", "a press on empty pixels wrote a key")
        self.assertEqual(empty["digest"], written["digest"],
                         "the edit data moved when nothing was grabbed - the digest does not tell the two apart")
        print("[t160] B: press on empty pixels left the digest at %s" % empty["digest"][:12])

    def test_C_g_and_r_start_a_modal_drag_that_writes_on_the_return(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        start = run["gizmos"][MODAL_G]["digest"]
        pressed = run["gizmos"][MODAL_G]
        self.assertEqual(pressed["attempted"], "0", "pressing G is not a write: it only starts the drag")
        self.assertEqual(run["gizmos"][MODAL_MOVE]["attempted"], "0", "a modal drag frame reached the write-back")
        translated = run["gizmos"][MODAL_RETURN]
        self.assertEqual(translated["attempted"], "1", "Return after the G drag never reached the write-back")
        self.assertEqual(translated["wrote"], "1", "Return after the G drag wrote no key")
        self.assertNotEqual(translated["digest"], start, "G + move + Return wrote nothing")
        rotated = run["gizmos"][MODAL_R_RETURN]
        self.assertEqual(rotated["attempted"], "1", "Return after the R drag never reached the write-back")
        self.assertEqual(rotated["wrote"], "1", "Return after the R drag wrote no key")
        self.assertNotEqual(rotated["digest"], translated["digest"], "R + move + Return wrote nothing")
        print("[t160] C: G %s -> %s, R -> %s" % (start[:12], translated["digest"][:12], rotated["digest"][:12]))

    def test_D_escape_drops_the_candidate_and_writes_nothing(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        confirmed = run["gizmos"][MODAL_R_RETURN]["digest"]
        dropped = run["gizmos"][MODAL_ESCAPE]
        self.assertEqual(dropped["attempted"], "0", "Esc reached the write-back - a drop writes nothing")
        self.assertEqual(dropped["digest"], confirmed,
                         "Esc moved the edit data: dropping the candidate wrote something")
        print("[t160] D: Esc left the digest at %s" % dropped["digest"][:12])

    def test_E_a_left_click_inside_a_modal_drag_no_longer_confirms(self):
        run = key_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        confirmed = run["gizmos"][MODAL_R_RETURN]["digest"]
        self.assertEqual(run["gizmos"][MODAL_CLICK_G]["attempted"], "0", "pressing G wrote something")
        self.assertEqual(run["gizmos"][MODAL_CLICK_MOVE]["attempted"], "0", "a modal drag frame wrote something")
        clicked = run["gizmos"][MODAL_CLICK]
        self.assertEqual(clicked["attempted"], "0",
                         "a left click inside a modal drag reached the write-back: the left button is no longer"
                         " the modal drag's confirmation")
        self.assertEqual(clicked["digest"], confirmed,
                         "a left click inside a modal drag changed the edit data (%s -> %s)"
                         % (confirmed[:12], clicked["digest"][:12]))
        print("[t160] E: the left click inside the modal drag left the digest at %s" % clicked["digest"][:12])

    def test_F_a_real_press_a_drag_and_a_release_are_one_call_each(self):
        """真鼠标那一路：每一次按下 / 拖动 / 松开都是那几条输入算子里的恰好一条调用。

        探针把七次真实指针事件（骨头上按下、再按一次抓手柄、拖一格、松开，中间键上按下 / 转一格 / 松开）
        交给视口控件：它一个算子名字都不点，只按下与松开。口上的监听者对每一次都说 calls=1，且那一条调用的
        名字与相位就是这一步该走的那一条（左键那几步是手柄那一路，中间键那三步是导航那一路）。

        画面那一半由 drag_picture_problems 在脚本那几步上判（拖动那一步自己不换批，点名 beat_viewport 那一步换的才是
        这次拖动的结果）；真事件之后画面落在哪儿由第八条判。这一条不判"输入取没取画面"：探针那一行只印控件
        手里那一批，装配而没有交接在那一行上是看不见的（换 scene 只有交接一条路）。
        """
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        at = run["at"]
        problems = pointer_problems(run["pointers"])
        problems += drag_picture_problems(at, run["views"], run["bone_pixels"])
        self.assertEqual(problems, [], "\n".join(problems))
        handed = run["pointers"]
        print("[t160] F: %d real pointer events, one call each: %r"
              % (HANDLED_BY_HAND, [(row["sent"], row["name"], row["params"]) for row in handed.values()]))
        print("[t160] F: the drag left the widget holding %s; the beat_viewport before it took %s (batch %s)"
              % (run["views"][at["move"]]["scene_upload"],
                 run["views"][at["move_picture"]]["scene_upload"],
                 run["views"][at["move_picture"]]["conclusion_batch_sha256"][:12]))

    def test_H_the_events_leave_their_picture_in_the_widget(self):
        """真事件这一路：那七次输入之后，控件手里那一张就是这些输入留下的那一版；器械之后经口点名的那一条
        beat_viewport 之后它仍在手里。

        器械点名也算点名 —— 那一条走的是口上唯一那一处（与脚本里写一条 mmdm.invoke_operator("beat_viewport") 同一个
        入口），并印它自己那一行的 [STEP] / [VIEWPORT] / [PIXELS]；器械不替谁踢拍。判三件事：七次事件开始时控件
        手里有一张；那一条 beat_viewport 之后控件拿着的就是它装的这一批，而这一批不是事件之前那一批（这些输入真的动了
        世界）；它装的姿态就是这些输入留下的那一份（指针又拖了一格，同一条读数里骨骼像素又挪了一格）。

        它判不了"某一次输入自己装配了一张"：探针在真事件那一行只印控件手里那一批（换它只有交接一条路），装配而
        没有交接在那里看不见；而常驻拍那一口钟在探针自己跑事件循环时照走 —— 相机或姿态一动它就换批，那是它的
        本事，不是输入取了画面。把"两次事件之间控件手里那一批变了"当"这次输入取了画面"，判的就成了钟响没响。
        """
        run = pointer_run()
        self.assertEqual(run["proc"].returncode, 0, run["blob"][-6000:])
        at = run["at"]
        problems = the_events_leave_their_picture_in_the_widget(at, run["views"], run["pointers"], run["bone_pixels"])
        self.assertEqual(problems, [], "\n".join(problems) + "\n" + run["blob"][-4000:])
        picture = run["views"][at["picture_after_the_events"]]
        print("[t160] H: the seven real events left the widget holding %s; the beat_viewport the instrument named (op #%d) took"
              " %s (batch %s), and the bone's pixel went from %s to %s"
              % (run["pointers"][0]["scene"], at["picture_after_the_events"], picture["scene_upload"],
                 picture["conclusion_batch_sha256"][:12], run["bone_pixels"][at["bone_pixel_after"]]["px"],
                 run["bone_pixels"][at["bone_pixel_after_the_events"]]["px"]))

    def test_G_the_pointer_reading_is_caught_when_it_is_doctored(self):
        """反证：把读数里的那几格改一处，同一个判定函数必须叫，并且点名改坏的那一步。"""
        run = pointer_run()
        at = run["at"]
        correct = dict(run["pointers"])
        dragged = DRAGGED
        two_calls = dict(correct)
        two_calls[dragged] = dict(correct[dragged], calls="2")
        wrong_operator = dict(correct)
        wrong_operator[dragged] = dict(correct[dragged], name="view_mouse")
        wrong_phase = dict(correct)
        wrong_phase[dragged] = dict(correct[dragged], params="phase=press")
        #   拖动那一步自己取了一张画面：手里那一批、以及装配出来那一批都动了。
        took_the_picture = dict(run["views"])
        took_the_picture[at["move"]] = dict(run["views"][at["move"]],
                                            scene_upload=run["views"][at["move_picture"]]["scene_upload"],
                                            conclusion_batch_sha256=run["views"][at["move_picture"]]
                                            ["conclusion_batch_sha256"])
        #   beat_viewport 什么都没取：手里那一批还是按下那一步的那一批。
        beat_took_nothing = dict(run["views"])
        beat_took_nothing[at["move_picture"]] = dict(run["views"][at["move_picture"]],
                                                      scene_upload=run["views"][at["press"]]["scene_upload"])
        #   beat_viewport 取的画面不是这次拖动留下的姿态：骨骼像素一步都没挪。
        beat_took_another_pose = dict(run["bone_pixels"])
        beat_took_another_pose[at["bone_pixel_after"]] = dict(run["bone_pixels"][at["bone_pixel_after"]],
                                                               px=run["bone_pixels"][at["bone_pixel"]]["px"])
        #   那七次事件开始时控件手里什么都没有：交接那一半根本没发生。
        no_picture_before_the_events = dict(correct)
        no_picture_before_the_events[0] = dict(correct[0], scene="-")
        #   器械点名的那条 beat_viewport 什么都没交：控件手里仍是事件留下的那一批。
        the_named_beat_took_nothing = dict(run["views"])
        the_named_beat_took_nothing[at["picture_after_the_events"]] = dict(
            run["views"][at["picture_after_the_events"]], scene_upload=correct[0]["scene"])
        #   它交的字节还是这些输入之前那一版（控件手里是新的身份、内容却是旧的）。
        the_named_beat_took_the_old_batch = dict(run["views"])
        the_named_beat_took_the_old_batch[at["picture_after_the_events"]] = dict(
            run["views"][at["picture_after_the_events"]],
            conclusion_batch_sha256=run["views"][at["empty"]]["conclusion_batch_sha256"])
        #   器械点名的那条 beat_viewport 取的是这些输入之前的那一份姿态：骨骼像素一步都没挪。
        the_named_beat_took_an_old_pose = dict(run["bone_pixels"])
        the_named_beat_took_an_old_pose[at["bone_pixel_after_the_events"]] = dict(
            run["bone_pixels"][at["bone_pixel_after_the_events"]],
            px=run["bone_pixels"][at["bone_pixel_after"]]["px"], py=run["bone_pixels"][at["bone_pixel_after"]]["py"])
        for label, doctored, views, bones in (
                ("event that became two calls", two_calls, run["views"], run["bone_pixels"]),
                ("event that went to the other operator", wrong_operator, run["views"], run["bone_pixels"]),
                ("event whose phase is the one of the press", wrong_phase, run["views"], run["bone_pixels"]),
                ("events that started with no picture in the widget", no_picture_before_the_events, run["views"],
                 run["bone_pixels"]),
                ("drag whose own call took the picture", correct, took_the_picture, run["bone_pixels"]),
                ("beat_viewport that took nothing", correct, beat_took_nothing, run["bone_pixels"]),
                ("beat_viewport that took another pose", correct, run["views"], beat_took_another_pose),
                ("the beat_viewport the instrument named that took nothing", correct, the_named_beat_took_nothing,
                 run["bone_pixels"]),
                ("the beat_viewport the instrument named that took the batch from before those inputs", correct,
                 the_named_beat_took_the_old_batch, run["bone_pixels"]),
                ("the beat_viewport the instrument named that took an old pose", correct, run["views"],
                 the_named_beat_took_an_old_pose)):
            with self.subTest(doctored=label):
                def judged(the_handed, the_views, the_bones):
                    return (pointer_problems(the_handed) or drag_picture_problems(at, the_views, the_bones)
                            or the_events_leave_their_picture_in_the_widget(at, the_views, the_handed, the_bones))
                self.assertEqual(judged(correct, run["views"], run["bone_pixels"]), [],
                                 "the control arm is red to begin with")
                self.assertTrue(judged(doctored, views, bones),
                                "the criterion stayed green on a reading whose %s was changed" % label)


if __name__ == "__main__":
    unittest.main()
