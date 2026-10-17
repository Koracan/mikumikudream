#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# WINDOW-MODULE: 本模块起窗口进程（**一次**：一台**真显示**的窗口串行地跑完整串请求），所以它在
#   tests/run_all_collect.py 的 WINDOW_COLD_START_BUDGETS 里有一笔预算 —— 那次冷启数是 worker 数出来
#   的（数在 subprocess.Popen 那条缝上），不是按耗时估的。这一笔买的就是唯一那一台窗口：截图必须是
#   一台真窗口（offscreen 的空壳一个像素都没有，那条命令按缺窗口具名拒绝）。
"""按下快门那一刻，照片照的是**会话此刻**的样子 —— 第一次按也一样。

判的是**行为与形状**（读数只来自这一跑自己交出来的答案、盘上那串字节，以及那条按需的只读 op）：

* **第一次按就是会话此刻那一帧**：经端口把游标挪到某一帧之后，**紧接着**按下的第一次快门写出来的
  字节，与同一状态下再按一次写出来的**逐字节相同**（同一个动作 ⇒ 同一批字节）。顺序反过来的话
  （"这一次点名要了外观"那条收尾留在整条请求**之后**），第一次快门照的是一棵**还没被交过**会话的
  窗口树，两串字节当场不同。这一条在**两帧**上各读一次（40 / 0），所以它不是一次巧合。
* **照片真的是那一帧的函数**：两帧上写出来的字节彼此不同（否则"按两次相同"这句话可以靠一张永远
  不变的图满足），而且那两串都不是空的。
* **窗口那一面**：那条按需的只读 op（widgets）报的视口那一格，在第一次快门**之后**就站在会话此刻
  那一帧上、身份是身份串、至少一个实例；而"交了几次"（handovers）在**一次**点名请求上恰好
  动一格 —— 这一半钉住"不是交两遍"：那条命令自己交过之后，端口那条收尾不该再交一次。
* **产品自己那一格**：每条答案里报的 sha256 / 字节数 / 那一对宽高就是盘上那份 PNG 的（判据自己按
  tools/hashing.py 算一遍、自己读 IHDR）；响应的 state 说这是**真窗口**、窗口那一对几何不是 0。
* **照片的大小跟着窗口走**：快照没有尺寸参数，它照的就是窗口此刻那么大（窗口自己先是 1280x800 的
  **请求**，而 Qt 不会把一扇窗压到它布局的最小尺寸之下）。所以这一份里没有一条臂可以假设 1280x800 ——
  两串字节要比的是**同一扇窗**上的两次快门，不是某个写死的尺寸。
* **反证能红**：同一条判据函数喂给"第一次照的是没被交过的窗口 / 交了两遍 / 两帧同一张图"的读数必须红，
  并点名它比的是哪两串字节；控制臂先自证真实读数本来是绿的。
* **常驻那一拍不是冻的**：切到实时预览、接着一个命令都不发，窗口手上那一批的**内容摘要**
  必须在十几拍里变过（两步：交接次数在动 + 交过去的字节在变）—— 身份是常量时它红。

harness 与别处共用：起窗口、发请求、收答案都是 tests/test_92_control_port.py 那个 Port（同一形状，
一台窗口跑完整串请求）；真显示那一档与 tests/test_98 里 shot 那条判据同一个写法。夹具是仓库里那对
单关节摆（动作只有 0 与 40 两帧，摆过去一定换一帧姿态）—— 这一条判的不是资产。
"""
import json
import os
import platform
import re
import struct
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from test_92_control_port import Port                 # noqa: E402 —— 既有那个起真窗口的 harness

import hashing                                        # noqa: E402 —— 盘上那份字节的 sha256（唯一一份实现）
import tmp_root                                       # noqa: E402

TMP = tmp_root.tmp_dir("t110-first-press")

#: 真显示那一档：截图的像素只有真窗口才有（offscreen 的空壳没有像素，那条命令按缺窗口具名拒绝）。
DISPLAY_PLATFORM = "windows"
#: 那条**按需**的只读 op（活控件读数）与它那块里的两半。
WIDGETS_OP = "widgets"
VIEWPORT_CELL = "viewport"
HANDOVERS_CELL = "handovers"
#: 这一组判据**显式声明**要看哪一份预览：真窗口缺省实时预览，而这一组判的是"端口点名那一次移交"
#: （第一次快门照的是会话此刻那一份、同一状态下两次照相逐字节相同）—— 那条结论的前提是**没人**在这中间把
#: 会话交给窗口，而实时预览下世界每按一次节拍就交给窗口一次，那条前提就没了。所以在装载的**同一条请求**
#: 里把这一格声明成导出预览（ADR-0035：真窗口上读那几格的办法就是先切到导出预览再读）。缺省值不参与。
EXPORT = "export"
#: 常驻那一拍的前提那一格：它与上面那一格是两件事（实时预览下世界每一拍都往前走）。
REAL_TIME = "real-time"
#: 常驻那一拍节拍的读数：5 次读、每次间隔 0.25 s（一拍 = 1000/30 ms ⇒ 这一段里走十几拍）。
BEAT_SAMPLES = 5
#: 两次采样之间等的那个事件（票 06：原来是 BEAT_GAP_S = 0.25 秒的睡）：窗口自报的移交计数
#: 再往前一格 —— 它动了就说明新的一批字节真的交过去了（下面那条判据判的就是它）。


#: 会话面上的那条命令（这一票唯一那条会写文件的命令）与它印答案那一行的标记。参数名 `path` 取自
#: 那条声明（算子面收的就是它）。
SCREENSHOT_COMMAND = "screenshot"
PRESS_MARKER = "SHOT"
#: 那一段脚本：经**算子面**跑那条算子（`screenshot`），把它答案里那份数据（这一跑自己产出的会话状态文档，那几个
#: 读数就在里面）**原样**印出来（判据读的就是产品自己的读数）。
PRESS_SCRIPT = ("import json\n"
                "import mmdm\n"
                "print('%s', json.dumps(mmdm.invoke_operator('%s', path=%%r)['data'], sort_keys=True))\n"
                % (PRESS_MARKER, SCREENSHOT_COMMAND))
#: 夹具（单关节摆：动作只有 0 与 40 两个关键帧）与两次挪游标落的帧。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-joint-pendulum.pmx")
MOTION = os.path.join(FIXTURES, "single-joint-pendulum.vmd")
STAND_FRAME = 40
OTHER_FRAME = 0
#: 视口那份场景的身份（身份串的形态；那一批的摘要是 batch_sha256）。
HEX64 = re.compile(r"^[0-9a-f]{64}$")
#: 那一批要上传的字节的**身份**（它不是内容摘要）。
BATCH_IDENTITY = re.compile(
    r"^frame:-?\d+/start:-?\d+/preview:[a-z-]+/sequence:\d+/edit:\d+/instances:\d+"
    r"/vertices:\d+/indices:\d+$")
PNG_MAGIC = bytes([137, 80, 78, 71, 13, 10, 26, 10])


def fold(text, limit=1200):
    joined = " / ".join(line.strip() for line in (text or "").split("\n") if line.strip())
    return joined[:limit]


def as_int(value, fallback):
    """一格整数读数：不是整数（含 bool）就交回 fallback —— **不许**用 or，0 是一个真的读数。"""
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else fallback


def png_size(path):
    """PNG 的 IHDR 里那一对宽高（判据自己读字节，不问产品）。"""
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != PNG_MAGIC or head[12:16] != b"IHDR":
        raise AssertionError("%s is not a PNG (first bytes: %r)" % (path, head[:16]))
    return struct.unpack(">II", head[16:24])


def press_problems(label, press):
    """一条答案自己报的那几格 vs 盘上那份字节（空 = 一致）。"""
    problems = []
    reported = press.get("reported") or {}
    if not reported:
        return ["%s: the operator answered no object at all (%s)"
                % (label, fold(json.dumps(press.get("answer") or {})))]
    path = press["path"]
    if not os.path.isfile(path):
        return ["%s: the press answered rc=%r and wrote nothing to %s (%s)"
                % (label, (press.get("answer") or {}).get("exit_code"), path,
                   fold(json.dumps(reported, sort_keys=True)))]
    on_disk = press.get("on_disk") or hashing.sha256_file(path)
    if reported.get("sha256") != on_disk:
        problems.append("%s: the answer reports sha256 %r while the bytes on disk are %r (%s)"
                        % (label, reported.get("sha256"), on_disk, os.path.basename(path)))
    size = os.path.getsize(path)
    if int(reported.get("bytes") or -1) != size:
        problems.append("%s: the answer reports %r bytes while the file is %d bytes"
                        % (label, reported.get("bytes"), size))
    if (int(reported.get("width") or 0), int(reported.get("height") or 0)) != png_size(path):
        problems.append("%s: the answer reports %rx%r while that PNG is %dx%d"
                        % (label, reported.get("width"), reported.get("height"), *png_size(path)))
    return problems


def same_bytes_problems(label, first, second):
    """同一个状态下按两次写出来的两串字节：必须逐字节相同（空 = 一致）。纯函数：正控与反证各喂一次。"""
    problems = []
    left = str((first.get("reported") or {}).get("sha256") or "")
    right = str((second.get("reported") or {}).get("sha256") or "")
    if not left or not right:
        return ["%s: one of the two presses reports no sha256 at all (%r vs %r)"
                % (label, left, right)]
    if left != right:
        problems.append("%s: the first press wrote %s and a second press in the same state wrote %s"
                        " (%s vs %s): the first picture is not the session's state as it stands now"
                        % (label, left, right, os.path.basename(first["path"]),
                           os.path.basename(second["path"])))
    disk_left = str(first.get("on_disk") or "")
    disk_right = str(second.get("on_disk") or "")
    if disk_left and disk_right and disk_left != disk_right:
        problems.append("%s: the two files on disk differ as well (%s vs %s)"
                        % (label, disk_left, disk_right))
    return problems


def batch_matches_pixels_problems(label, viewport):
    """控件手上那一批**是拿哪一对像素装配的** vs 控件此刻自己那一对（空 = 配得上）。

    纯函数：正控与反证各喂一次。装配出来的相机矩阵是 aspect 的函数，而 aspect 就是控件那一对像素的
    宽/高 —— 所以"控件手上那一批"与"它此刻的像素"必须始终是同一对，否则同一个会话状态会因为
    **画在哪种宽高比上**而是两种东西（照片照到的是哪一对，取决于布局是这一刻之前还是之后生效的）。
    """
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %r" % (label, viewport)]
    pixels = (as_int(viewport.get("pixel_width"), -1), as_int(viewport.get("pixel_height"), -1))
    batch = (as_int(viewport.get("batch_width"), -1), as_int(viewport.get("batch_height"), -1))
    if min(pixels) <= 0:
        return ["%s: the viewport reports no pixels of its own (%dx%d), so nothing can be judged here: %s"
                % (label, pixels[0], pixels[1], json.dumps(viewport, sort_keys=True))]
    if pixels != batch:
        return ["%s: the batch the viewport holds was assembled for %dx%d while the widget's own pixels are"
                " %dx%d: the projection it will be drawn with belongs to another width/height ratio"
                % (label, batch[0], batch[1], pixels[0], pixels[1])]
    return []


def frame_dependence_problems(label, first, other):
    """两帧上写出来的字节必须不同：不然"按两次相同"这句话可以靠一张永远不变的图满足。"""
    if (first.get("reported") or {}).get("sha256") != (other.get("reported") or {}).get("sha256"):
        return []
    return ["%s: the two frames wrote the same bytes (%s): the picture does not follow the frame the"
            " session stands on" % (label, (first.get("reported") or {}).get("sha256"))]


def handover_problems(label, before, after, wanted):
    """这一段请求把会话交给控件**几次**：点名一次 ⇒ 恰好交一次（那条命令自己交过就不许再交）。

    这一格数的是**有人点名**那几笔。控件自己那一对像素变了引起的那次重装记在另一本账上
    （`geometry_handovers`）：那是同一份会话状态按另一对宽高比重装一遍，不是第二份状态。
    """
    moved = int(after.get(HANDOVERS_CELL) or 0) - int(before.get(HANDOVERS_CELL) or 0)
    if moved == wanted:
        return []
    return ["%s: the hand-over count moved by %d over %d naming request(s) (expected %d): %s -> %s"
            % (label, moved, wanted, wanted, before.get(HANDOVERS_CELL), after.get(HANDOVERS_CELL))]


def window_standing_problems(label, widgets, state):
    """窗口那一面：视口那一格此刻就是会话此刻那一帧、身份非空、至少一个实例（空 = 一致）。"""
    problems = []
    viewport = widgets.get(VIEWPORT_CELL)
    if not isinstance(viewport, dict):
        return ["%s: the on-demand reading carries no viewport at all: %s"
                % (label, json.dumps(widgets, sort_keys=True))]
    identity = str(viewport.get("identity") or "")
    #   两格分开看：身份那一格判形状，内容摘要那一格判 64 位（它是这一条按需读数
    #   自己点名要的）。
    if not BATCH_IDENTITY.match(identity):
        problems.append("%s: the viewport holds no scene of its own (identity=%r)"
                        % (label, viewport.get("identity")))
    elif not HEX64.match(str(viewport.get("batch_sha256") or "")):
        problems.append("%s: the viewport reading carries no content digest for the batch it holds (%r)"
                        % (label, viewport.get("batch_sha256")))
    else:
        if int(viewport.get("instances") or 0) < 1:
            problems.append("%s: the scene the viewport holds has no instance in it: %s"
                            % (label, json.dumps(viewport)))
        if as_int(viewport.get("frame"), -1) != as_int(state.get("frame"), -2):
            problems.append("%s: the viewport's own scene is frame %s while the session stands at %s"
                            % (label, viewport.get("frame"), state.get("frame")))
    return problems


class TheFirstPressShowsTheSessionTest(unittest.TestCase):
    """一台真显示窗口上：挪一次游标，**第一次**快门写出来的就是会话此刻那一帧的字节。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.port = Port(label="t110-first-press", env={"QT_QPA_PLATFORM": DISPLAY_PLATFORM})
        if cls.port.port is None:
            raise AssertionError("the window opened no control port at all: %s"
                                 % fold("\n".join(cls.port.lines)))
        #   装载（模型 + 动作）与"这一格是导出预览"落在**同一条请求**里：一条请求是原子的，节拍器插不进
        #   中间 ⇒ 从会话出现的第一刻起它就在导出预览下（世界不会自己往下走，窗口一次都不会被交上去）。
        #   声明必须跟在**最后一次装载**后面：每一次装载都把这一格翻回缺省（"每次会话回默认"），
        #   而缺省在真窗口上就是实时预览 —— 那正是这一条判据的前提要掐掉的那一支。
        cls.opening = cls.run_script("mmdm.invoke_operator('open_model', path=%r)['data']\nmmdm.invoke_operator('open_motion', path=%r)['data']\n"
                                     "mmdm.invoke_operator('set_preview', name=%r)['data']" % (MODEL, MOTION, EXPORT))
        if not cls.opening.get("ok"):
            raise AssertionError("opening the fixture in the export preview did not run: %s"
                                 % fold(json.dumps(cls.opening)))
        #   前提：到这儿为止没有任何一条请求点名要外观 ⇒ 窗口一次都没被交过（下面那条读数判它）。
        cls.before_anything = cls.widgets()
        #   两次挪游标，各按两次快门：第一次与第二次是这一条判据的两半。
        cls.presses = [cls.press_of("frame 40", STAND_FRAME, "at-40"),
                       cls.press_of("frame 0", OTHER_FRAME, "at-0")]

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "port", None) is not None:
            cls.port.close()

    # ---- 这一台窗口上的几件小事（只有一处实现，判据不自己拼请求）----

    @classmethod
    def ask(cls, request):
        return cls.port.ask_json(request)

    @classmethod
    def run_script(cls, code):
        return cls.ask({"op": "run_script", "script": "import mmdm\n" + code})

    @classmethod
    def widgets(cls):
        """那条**按需**的只读 op：窗口自己手里那份场景与"交过几次"。"""
        block = cls.ask({"op": WIDGETS_OP}).get(WIDGETS_OP)
        return block if isinstance(block, dict) else {}

    @classmethod
    def printed(cls, answer, marker):
        for line in (answer.get("text") or "").splitlines():
            if line.startswith(marker + " "):
                return json.loads(line[len(marker) + 1:])
        raise AssertionError("the script printed no %s line: %s"
                             % (marker, fold(json.dumps(answer))))

    @classmethod
    def press(cls, path):
        """按一次快门：那条算子的答案自己印出来，判据读的就是它（盘上那份另算一遍）。"""
        if os.path.isfile(path):
            os.remove(path)
        answer = cls.ask({"op": "run_script", "script": PRESS_SCRIPT % path})
        reported = cls.printed(answer, PRESS_MARKER)
        record = {"path": path, "answer": answer, "reported": reported,
                  "state": answer.get("state") or {}}
        record["on_disk"] = hashing.sha256_file(path) if os.path.isfile(path) else ""
        print("[T110] press %-16s reported sha256=%s bytes=%-7s %sx%s; on disk sha256=%s (%s bytes)"
              % (os.path.basename(path), reported.get("sha256"), reported.get("bytes"),
                 reported.get("width"), reported.get("height"), record["on_disk"],
                 os.path.getsize(path) if os.path.isfile(path) else -1))
        return record

    @classmethod
    def press_of(cls, label, frame, stem):
        """挪一次游标（端口驱动），然后按两次快门，前后各读一次那条按需的读数。"""
        moved = cls.run_script("mmdm.invoke_operator('set_frame', frame=%d)['data']" % frame)
        if not moved.get("ok"):
            raise AssertionError("the cursor move to frame %d did not run: %s"
                                 % (frame, fold(json.dumps(moved))))
        before = cls.widgets()
        first = cls.press(os.path.join(TMP, stem + "-first.png"))
        after_the_first = cls.widgets()
        second = cls.press(os.path.join(TMP, stem + "-second.png"))
        after_the_second = cls.widgets()
        record = {"label": label, "frame": frame, "moved": moved.get("state") or {},
                  "before": before, "first": first, "after_the_first": after_the_first,
                  "second": second, "after_the_second": after_the_second}
        print("[T110] cursor -> frame %-3s session says frame=%s end_frame=%s; handovers %s -> %s -> %s"
              % (frame, record["moved"].get("frame"), record["moved"].get("end_frame"),
                 before.get(HANDOVERS_CELL), after_the_first.get(HANDOVERS_CELL),
                 after_the_second.get(HANDOVERS_CELL)))
        print("[T110]   viewport before the first press: %s"
              % json.dumps((before.get(VIEWPORT_CELL) or {}), sort_keys=True))
        print("[T110]   viewport after the first press:  %s"
              % json.dumps((after_the_first.get(VIEWPORT_CELL) or {}), sort_keys=True))
        return record

    # ---- 判据 ----

    def test_the_resident_beat_keeps_handing_over_new_bytes(self):
        """常驻那一拍真的把**新一批字节**交给了窗口（画面不是冻着的）。

        前提：这一条自己把这一格切成实时预览，并让世界站到游标那一帧上（同一条请求里那条点名取外观的命令
        会顺手把世界带到那里）；接下来**没有人发命令**，只让节拍器跑。

        为什么这一条存在：窗口那一处收尾比的是**身份**（“手上那份就是这一份”）。身份若是常量，
        去重就一直以为“同一批”、再也不把新场景交上去 —— 画面冻在第一批字节上，而它每一格的形状
        仍然全部合规。这一条判的就是那个坏法的读数：窗口手上那一批的**内容摘要**必须动。
        """
        switched = self.run_script("mmdm.invoke_operator('set_preview', name=%r)['data']" % REAL_TIME)
        self.assertTrue(switched.get("ok"), "switching this window to the real-time preview did not"
                                            " run: %s" % fold(json.dumps(switched)))
        #   那条点名取外观的命令会顺手把世界带到游标那一帧上 —— 常驻那一拍的前提就是世界站在游标上。
        handover = self.run_script("mmdm.invoke_operator('appearance')['data']")
        self.assertTrue(handover.get("ok"), "naming the appearance did not run: %s"
                                            % fold(json.dumps(handover)))
        state = handover.get("state") or {}
        state = switched.get("state") or {}
        self.assertEqual(state.get("preview"), REAL_TIME,
                         "this window did not end up in the real-time preview, so the resident beat is"
                         " not the thing being read here: %s" % fold(json.dumps(state, sort_keys=True)))
        readings = []
        while len(readings) < BEAT_SAMPLES:
            block = self.widgets()
            viewport = block.get(VIEWPORT_CELL) or {}
            problems = window_standing_problems("the resident beat, reading %d" % len(readings), block, state)
            self.assertEqual(problems, [], "\n".join(problems))
            readings.append({"handovers": block.get(HANDOVERS_CELL),
                             "frame": viewport.get("frame"),
                             "identity": viewport.get("identity"),
                             "batch_sha256": viewport.get("batch_sha256")})
            if len(readings) < BEAT_SAMPLES:
                #   票 06：这里原来睡 BEAT_GAP_S（"两次采样之间让常驻那一拍走一格"）。现在等的是
                #   **产品自报**的那个计数真的动了 —— 也就是这条判据自己要看的那件事（窗口又收下
                #   一批新字节）发生了，判据不掐表、也不睡。等不到由 runner 那道停滞检测收走。
                previous = int(readings[-1]["handovers"] or 0)
                while int(self.widgets().get(HANDOVERS_CELL) or 0) <= previous:
                    pass
        for reading in readings:
            print("[T110] resident beat: handovers=%s frame=%s batch_sha256=%s"
                  % (reading["handovers"], reading["frame"], reading["batch_sha256"]))
        digests = [str(reading["batch_sha256"]) for reading in readings]
        #   两步：先判“拍真的在跑”（交接次数在动），再判“交过去的东西在变”。
        handed = int(readings[-1]["handovers"] or 0) - int(readings[0]["handovers"] or 0)
        self.assertGreater(handed, 0, "the resident beat did not hand the session over once while this"
                                      " window sat in the real-time preview: %s" % json.dumps(readings))
        self.assertGreater(len(set(digests)), 1,
                           "the window held one and the same batch of bytes through %d resident beats"
                           " (%s): the picture is frozen, so the hand-over compared something that never"
                           " moves (a constant identity would read exactly like this)"
                           % (handed, json.dumps(readings)))

    def test_the_window_holds_nothing_until_a_request_names_the_appearance(self):
        """前提：任何快门之前窗口一次都没被交过 —— 所以"第一次按"是**真的**第一次。"""
        print("[T110] the premise: %s, %s cpu(s), a %s window, the pendulum fixture, the %s preview"
              % (platform.platform(), os.cpu_count(), DISPLAY_PLATFORM, EXPORT))
        self.assertEqual(self.presses[0]["first"]["state"].get("preview"), EXPORT,
                         "this window is not reading the export preview, so the world would keep handing"
                         " itself over between the two presses: %s"
                         % json.dumps(self.presses[0]["first"]["state"], sort_keys=True))
        start = self.before_anything
        print("[T110] the on-demand reading before any press: %s" % json.dumps(start, sort_keys=True))
        viewport = start.get(VIEWPORT_CELL) or {}
        self.assertEqual(str(viewport.get("identity") or ""), "",
                         "the viewport already holds a batch of bytes before any request named the"
                         " appearance => this criterion cannot tell the first press from the second: %s"
                         % json.dumps(start, sort_keys=True))
        self.assertEqual(int(viewport.get("instances") or 0), 0,
                         "the viewport holds an instance before any request named the appearance: %s"
                         % json.dumps(start, sort_keys=True))
        problems = window_standing_problems("the first press on frame 40",
                                            self.presses[0]["after_the_first"],
                                            self.presses[0]["first"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_first_press_after_a_cursor_move_writes_the_sessions_own_state(self):
        """核心：两次挪游标之后**各自第一次**按的快门，都与同一状态下的第二次逐字节相同。"""
        problems = []
        for record in self.presses:
            label = "the first press after the cursor moved to %s" % record["label"]
            problems += same_bytes_problems(label, record["first"], record["second"])
            #   那一格自己也要说得清是哪一帧：这条请求跑在会话此刻那一帧上。
            self.assertEqual(as_int(record["first"]["state"].get("frame"), -1), record["frame"],
                             "%s: the request ran while the session stood on frame %r, not %r"
                             % (label, record["first"]["state"].get("frame"), record["frame"]))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_picture_follows_the_frame_the_cursor_moved_to(self):
        """两帧上写出来的字节彼此不同：照片是**那一帧**的函数，不是一张永远不变的图。"""
        first = self.presses[0]["first"]
        other = self.presses[1]["first"]
        print("[T110] frame %d wrote %s (%s bytes); frame %d wrote %s (%s bytes)"
              % (STAND_FRAME, first["reported"].get("sha256"),
                 os.path.getsize(first["path"]) if os.path.isfile(first["path"]) else -1,
                 OTHER_FRAME, other["reported"].get("sha256"),
                 os.path.getsize(other["path"]) if os.path.isfile(other["path"]) else -1))
        problems = frame_dependence_problems("the first press on frame %d against frame %d"
                                            % (STAND_FRAME, OTHER_FRAME), first, other)
        for record in self.presses:
            size = os.path.getsize(record["first"]["path"]) if os.path.isfile(record["first"]["path"]) else 0
            if size <= 0:
                problems.append("the press on %s wrote an empty file" % record["label"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_every_press_reports_the_bytes_it_wrote_and_they_come_from_a_real_window(self):
        problems = []
        for record in self.presses:
            for which in ("first", "second"):
                label = "the %s press after the cursor moved to %s" % (which, record["label"])
                press = record[which]
                problems += press_problems(label, press)
                #   "有没有真窗口"不在**会话状态**里（它是**宿主**的事实）：这一格今天读的是**这一张
                #   照片自己那份答案**（界面层那一侧的读数）—— 它说的是"这张照片来自一个真窗口"。
                reported_window = press["reported"].get("has_window")
                if reported_window is not True:
                    problems.append("%s: this answer does not come from a real window: %s"
                                    % (label, json.dumps(press["reported"], sort_keys=True)))
                reported = press["reported"]
                if (int(reported.get("window_width") or 0), int(reported.get("window_height") or 0)) == (0, 0):
                    problems.append("%s: the window geometry in the answer is 0x0: %s"
                                    % (label, json.dumps(reported, sort_keys=True)))
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_window_is_handed_the_session_once_per_press(self):
        """点名那条命令自己把窗口交掉 ⇒ 端口那条收尾不许再交一次（交两次这一格会走两格）。"""
        problems = []
        for record in self.presses:
            label = "the first press after the cursor moved to %s" % record["label"]
            problems += handover_problems(label, record["before"], record["after_the_first"], 1)
            problems += handover_problems("the second press after the cursor moved to %s" % record["label"],
                                          record["after_the_first"], record["after_the_second"], 1)
            #   而且那份交给窗口的东西就是**会话此刻**那一帧（身份与帧号都现读）。
            problems += window_standing_problems(label, record["after_the_first"],
                                                 record["first"]["state"])
            problems += window_standing_problems("the second press after the cursor moved to %s"
                                                  % record["label"], record["after_the_second"],
                                                 record["second"]["state"])
        self.assertEqual(problems, [], "\n".join(problems))

    def test_the_batch_the_viewport_holds_carries_its_own_pixels(self):
        """控件手上那一批必须配得上它自己那一对像素 —— 读的是产品自报的两个数，不是像素，也不取时间。

        为什么这一条与上面那两条（两串字节相同 / 两帧不同）不是同一件事：那两条判的是**照片**，而照片
        只有在"两次快门恰好都取到了同一对像素"时才说明装配是对的。这一条判的是**装配**：控件此刻的
        pixel_* 与它手上那一批的 batch_* 必须逐位相等。中间只要有一次布局重排落地（面板多出几行、
        用户推一下那条分隔线、某句文案换一种语言写得长一点），那两对数就会分开 —— 一张照片照到旧的那
        一对、另一张照到新的，两串字节当场不同，而**原因**在这两对数上说得干干净净。

        两条臂由环境注入开出来（缺省都不存在，产品逐字不变）：`MMDM_WINDOW_PANE_STEP=<px>` 在第一批
        字节交上去之后把大纲那条分隔线推开 <px>（用户拖那条线做的是同一件事），于是"像素在装配之后变了"
        这件事真的发生；`MMDM_VIEWPORT_IGNORE_GEOMETRY=1` 让窗口不去理它（这就是修复之前那条路）。
        两条一起开 ⇒ 每一条判据都必须红并点名；只开第一条（或者都不开）⇒ 绿。
        """
        problems = []
        for record in self.presses:
            for which in ("first", "second"):
                problems += batch_matches_pixels_problems(
                    "the viewport after the %s press at %s" % (which, record["label"]),
                    record["after_the_" + which].get(VIEWPORT_CELL) or {})
        self.assertEqual(problems, [], "\n".join(problems))
        #   反证臂：同一条判据函数喂给"那一批是拿另一对像素装配的"读数必须红，并点名两对数。
        record = self.presses[0]
        control = batch_matches_pixels_problems("the control arm", record["after_the_first"].get(VIEWPORT_CELL) or {})
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        crooked = dict(record["after_the_first"].get(VIEWPORT_CELL) or {})
        crooked["batch_width"] = as_int(crooked.get("batch_width"), 0) + 1
        problems = batch_matches_pixels_problems("a batch assembled for another pixel pair", crooked)
        self.assertTrue(problems, "a batch whose assembly used another pixel pair is still judged as fine =>"
                                  " this criterion spins on nothing")
        self.assertIn("%dx%d" % (crooked["batch_width"], as_int(crooked.get("batch_height"), 0)),
                      "\n".join(problems))

    def test_a_first_press_that_photographs_an_unhanded_window_turns_that_criterion_red(self):
        #   反证臂：同一条判据函数喂给"第一次照的是还没被交过的窗口"那份读数必须红，并点名两串字节。
        record = self.presses[0]
        control = same_bytes_problems("the first press after the cursor moved to %s" % record["label"],
                                      record["first"], record["second"])
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        stale = dict(record["first"])
        stale["reported"] = dict(record["first"]["reported"])
        stale["reported"]["sha256"] = "0" * 64
        problems = same_bytes_problems("the first press after the cursor moved to %s" % record["label"],
                                       stale, record["second"])
        self.assertTrue(problems, "a first press that photographed a window nobody had handed the"
                                  " session to is still judged as fine => this criterion spins on"
                                  " nothing")
        self.assertIn("0" * 64, "\n".join(problems))
        self.assertIn(str(record["second"]["reported"].get("sha256")), "\n".join(problems))

    def test_handing_the_window_twice_and_a_picture_that_ignores_the_frame_turn_those_criteria_red(self):
        #   反证臂（另外两条）：交两遍那一格、以及两帧写出同一张图，都必须红。
        record = self.presses[0]
        control = handover_problems("the first press", record["before"], record["after_the_first"], 1)
        self.assertEqual(control, [], "the control arm is red to begin with: %s" % control)
        twice = dict(record["after_the_first"])
        twice[HANDOVERS_CELL] = int(record["after_the_first"].get(HANDOVERS_CELL) or 0) + 2
        problems = handover_problems("the first press", record["before"], twice, 1)
        self.assertTrue(problems, "a request that was handed the session twice is still judged as fine"
                                  " => that criterion spins on nothing")
        self.assertIn(str(twice[HANDOVERS_CELL]), "\n".join(problems))
        frozen = dict(record["second"])
        frozen["reported"] = dict(record["first"]["reported"])
        problems = frame_dependence_problems("the first press on frame %d against frame %d"
                                            % (STAND_FRAME, OTHER_FRAME), record["first"], frozen)
        self.assertTrue(problems, "two frames that wrote the same picture are still judged as fine =>"
                                  " that criterion spins on nothing")
        self.assertEqual(frame_dependence_problems("the control arm", record["first"],
                                                   self.presses[1]["first"]), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
