#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 36：会话的诚实 —— ① 装载时的**载体自检**（写回不许静默）；② 播放/擦洗的末帧 = **活**范围。

本文件钉两件（票面 (i)/(ii) 逐条对应），每件都带**会失败的路**（反证 = 红 -> 还原 + touch -> 绿）：

  (i) **载体自检**（票 32 的判据，GUI 侧把它变成「会话记得住的事」）：
      判据是「把刚读进来的内部动作重新编码，与源文件的原始字节逐字节比」（eval/vmd_draft.h 的
      reproduce_motion，与 CLI 的 execute **同一份实现**）。装载时算一次，结论留在会话里、在
      --timeline-dump 的 JSON 的 carrier 对象里可见。
      * 正控（可复现）：入库样机 content-rich.vmd -> identical=true、长度 == 盘上那份文件的长度；
      * 反例（不可复现）：cam-authored.vmd（**库内**副本 assets/mmd-authored/，真实 MMD 产物，
        带灯光/自阴影段 —— 内部动作没有这两个通道）-> not_reproducible=true、首差偏移 367
        （与票 32 的实测表同一个常数）、两个长度都点名；
      * **写回路径不许静默**：拿同一份动作做一次真编辑（gizmo 的 setkey），缝必须**响亮地点名**
        首差偏移 + 两个长度（照 CLI 那句话的形状 motion_edit.source_not_reproducible），
        **但照样保存**（status=ok、wrote_edit=true、产品字节编出来了）—— 这是与 CLI 的 execute
        **有意**的差别（CLI 对同一份文件是**拒绝**的），理由写在 docs/build/qt-gui.md §19.2。
      * 反证（会红的路）：把缝里那条点名去掉（或只放在 JSON 里、不打在控制台上）⇒ 本类的用例红。

  (ii) **末帧 = 活范围**（Scene::timeline.end），装载记录（meta().end_frame）只作诊断：
      票 33 让「活范围」在编辑之后变（删掉末帧的键 ⇒ 它缩小）。若播放/擦洗仍按装载记录走，
      用户就会播到**已经没有键的帧**上（票面点名的那个错）。
      * 数据路径：$MMDM_TIMELINE_SHRINK_LAST_FRAME=1（**测试注入**：走唯一的写回缝删掉末帧上的
        骨键 + 重算派生量）之后，--timeline-play 到「装载记录之内、活范围之外」的那一帧必须
        **点名拒绝**，而且点名里两个末帧都在；不注入时同一段播放是绿的（正控）；
      * 控件路径：同一次注入之后，面板报告的 end（活范围）必须 != load_end（装载记录），播放到
        活范围的末帧必须**暂停**、绝不超过它（票 15 的旧语义是「按装载记录停」）。
      * 反证（会红的路）：把 tick() 的末尾换回装载记录 / 把 attach 时抄下来的 end 当末帧 ⇒
        控件那条用例红；把 advance()（以及 go_to 的上界）换回 meta_.end_frame ⇒ 数据路径那条红。
      * ★ 这条**取代**了票 15 记录过的一条边界语义（「播放/擦洗的末帧 = 装载记录」）★：
        由谁取代、为什么，写在 docs/build/qt-gui.md §14.9 的更新段与 §19.3（票 36 显式更新
        票 15 的记录，不做静默改动）。

跳过与红的分界：
  * 模型 = require_miku()：**缺 ⇒ 红**（第三类资产，没有 skip 这条路）；
  * 源动作 = **入库样机**（票 55a/55b 生成、随仓库走）：载体自检那一半用 content-rich.vmd（逐字节可复现），
    活范围那一半用 shrinkable-tail.vmd（末帧 620 上只有两条骨键 ⇒ 删掉之后活范围真的缩到 615）。
    两者缺了都是**红**，不是 skip；
  * ★ 票 52 ★ collect2/cam-authored.vmd 改读**库内** assets/mmd-authored/cam-authored.vmd（票 48 入库）
    ⇒ 库内文件缺了是**红**（不是 skip）：它随仓库走，没有「本机没采过」这回事。
"""
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t36-session-honesty")
# ★ 票 55b ★：源动作改读**入库样机**（原来读 .dsh/ground/ 下的第三方动作）。
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
CONTENT_MOTION = os.path.join(FIXTURES, "content-rich.vmd")          # 逐字节可复现（载体自检的正控）
TAIL_MOTION = os.path.join(FIXTURES, "shrinkable-tail.vmd")          # 活范围可收缩的那一份
# ★ 票 52：改读**库内**（assets/mmd-authored/）★ 判据的常数一个都没改：379 / 416 / 首差 367 照旧。
AUTHORED = os.path.join(ROOT, "assets", "mmd-authored")
CAM_REL = ("cam-authored.vmd",)


def mmd_authored(*relparts):
    """要一份库内的真实 MMD 产物（路径相对 assets/mmd-authored/）：**缺了就是红**，不是 skip。

    库内字节随仓库走（票 48 零改动入库）⇒ 不依赖任何本机采集现场，"干净克隆 ⇒ 响亮 skip"
    那条针对 `.dsh/` 下第三方采集的纪律不适用：它不在 = 这棵树不完整。
    """
    path = os.path.join(AUTHORED, *relparts)
    if not os.path.isfile(path):
        raise AssertionError(
            "库内的真实 MMD 产物不在：%s —— 它随仓库走（assets/mmd-authored/，票 48 入库、票 52 起"
            "消费者读这里，不再读 .dsh/ground/collect2/）。缺了 = 这棵树不完整 ⇒ **红**（不是 skip）。"
            % path)
    return path


# 票 32 的实测表里那份真实产物：「重编码 379 字节 vs 源文件 416 字节，首差在 367」。
# 这里**再钉一次**（同一个常数、两处独立的用例），所以它不是「实现自己印的数字」。
CAM_REENCODED_BYTES = 379
CAM_SOURCE_BYTES = 416
CAM_FIRST_DIFFERENCE = 367
# 探针那一行（schema 固定；票 36 在末尾**追加**了 load_end —— 票 15 的解析器只认到 interval_ms）。
PANEL_LINE = re.compile(
    r"^\[OK\] gui timeline panel: slider=(?P<slider>\d+) value=(?P<value>-?\d+) frame=(?P<frame>-?\d+) "
    r"start=(?P<start>-?\d+) end=(?P<end>-?\d+) playing=(?P<playing>\d) interval_ms=(?P<interval_ms>\d+) "
    r"time=(?P<time>\S+) seconds=(?P<seconds>\S+) cache=(?P<cache>\S+) has_session=(?P<has_session>\d) "
    r"edit_records=(?P<edit_records>\d+) bone=(?P<bone>\S*) vertex=(?P<vertex>\S*) "
    r"fingerprint=(?P<fingerprint>\S*) error=(?P<error>.*?) load_end=(?P<load_end>-?\d+) ?$")
# 会改变本票判定的环境变量：每个用例都**显式清掉**（不显式清环境时「本机绿」证明不了什么）。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS",
              "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT", "MMDM_PICK_IGNORE_BOUNDS",
              "MMDM_PICK_NEAREST_BONE")
CAM_BONE = "センター"          # cam-authored.vmd 的骨段是空的 ⇒ 这次编辑是在**没有键**的骨上插一条
CAM_EDIT = "setkey:%s:0:1,2,3:0,0,0,1" % CAM_BONE
SHRINK = "MMDM_TIMELINE_SHRINK_LAST_FRAME"


def run_gui(*argv, **kwargs):
    """跑一次 mmdm_gui：自己把 <Qt>/bin 前置到 PATH，**显式清掉**本票相关的注入，再设 offscreen。"""
    timeout = kwargs.pop("timeout", 900)
    extra = kwargs.pop("env", None) or {}
    if kwargs:
        raise TypeError("run_gui 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def work_path(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def timeline_dump(name, model, motion, *argv, **kwargs):
    """跑一次 --timeline-dump。返回 (proc, JSON 或 None)（红的时候 JSON 也要留下 —— 它就是字据）。"""
    path = work_path(name + ".json")
    full = ["--timeline-dump", path, "--model", model, "--motion", motion]
    full.extend(argv)
    proc = run_gui(*full, env=kwargs.pop("env", None), timeout=kwargs.pop("timeout", 900))
    if kwargs:
        raise TypeError("timeline_dump 收到多余的关键字参数：%r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def gizmo_dump(name, model, motion, *ops, **kwargs):
    path = work_path(name + ".json")
    full = ["--gizmo-dump", path, "--model", model, "--motion", motion, "--frame", "0"]
    env = kwargs.pop("env", None)
    for op in ops:
        full.extend(["--gizmo-op", op])
    proc = run_gui(*full, env=env, timeout=kwargs.pop("timeout", 900))
    if kwargs:
        raise TypeError("gizmo_dump 收到多余的关键字参数：%r" % (kwargs,))
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data


def panel_states(text):
    """探针的每一步 report（**票 36 的解析器**：比票 15 的多认末尾的 load_end）。"""
    states = []
    for line in text.splitlines():
        match = PANEL_LINE.match(line)
        if match:
            states.append(match.groupdict())
    return states


def log_lines(data):
    return data.get("log", []) if data else []


class CarrierSelfCheckTest(unittest.TestCase):
    """(i) 装载时的载体自检：结论留在会话里、在 dump 的 JSON 里可见、写回时照念。"""

    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.source = CONTENT_MOTION
        cls.cam = mmd_authored(*CAM_REL)
        cls.bone = CAM_BONE

    def test_reproducible_source_says_identical(self):
        """正控：content-rich.vmd 逐字节可复现 ⇒ matches_source=true，长度就是盘上那份文件的长度。"""
        proc, data = timeline_dump("carrier-prototype", self.model, self.source, "--timeline-scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        carrier = data["carrier"]
        size = os.path.getsize(self.source)
        self.assertTrue(carrier["checked"], "装载时没有跑载体自检：%r" % (carrier,))
        self.assertTrue(carrier["ok"], "重编码失败：%r" % (carrier,))
        self.assertTrue(carrier["matches_source"], "content-rich.vmd 应当逐字节可复现：%r" % (carrier,))
        self.assertFalse(carrier["not_reproducible"], "自相矛盾：%r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], size,
                         "源文件长度不是盘上那份文件的实际长度（判据被带偏了）：%r" % (carrier,))
        self.assertEqual(carrier["reencoded_bytes"], size, "可复现就该长度相同：%r" % (carrier,))
        self.assertIn("motion_edit.carrier", text_of(proc), "可复现时也要有那句 INFO（判据的另一半）")
        self.assertNotIn("source_not_reproducible", text_of(proc),
                         "可复现的文件被点名成不可复现（过度判红）：%s" % text_of(proc))

    def test_not_reproducible_source_is_named_with_offset_and_both_lengths(self):
        """反例：真实产物 cam-authored.vmd（灯光/自阴影段内部动作装不下）⇒ 响亮地点名。"""
        proc, data = timeline_dump("carrier-cam", self.model, self.cam, "--timeline-scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        carrier = data["carrier"]
        text = text_of(proc)
        self.assertTrue(carrier["checked"], "装载时没有跑载体自检：%r" % (carrier,))
        self.assertTrue(carrier["ok"], "重编码本身应当是成功的（编码失败是另一条路）：%r" % (carrier,))
        self.assertFalse(carrier["matches_source"], "这份文件不可能逐字节复现：%r" % (carrier,))
        self.assertTrue(carrier["not_reproducible"], "会话没有把结论记成不可复现：%r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], os.path.getsize(self.cam),
                         "源文件长度不是盘上那份文件的实际长度：%r" % (carrier,))
        # 三个数字都要在（首差偏移 + 两个长度），而且与票 32 的实测表一致。
        self.assertEqual(carrier["first_difference"], CAM_FIRST_DIFFERENCE,
                         "首差偏移与票 32 的实测表不一致：%r" % (carrier,))
        self.assertEqual(carrier["reencoded_bytes"], CAM_REENCODED_BYTES,
                         "重编码字节数与票 32 的实测表不一致：%r" % (carrier,))
        self.assertEqual(carrier["source_bytes"], CAM_SOURCE_BYTES,
                         "源文件字节数与票 32 的实测表不一致：%r" % (carrier,))
        self.assertIn("motion_edit.source_not_reproducible", text, "装载时没有响亮地点名：%s" % text)
        for number in (str(CAM_REENCODED_BYTES), str(CAM_SOURCE_BYTES), str(CAM_FIRST_DIFFERENCE)):
            self.assertIn(number, carrier["problem"], "点名里缺数字 %s：%r" % (number, carrier["problem"]))
        self.assertIn("first difference is at byte", carrier["problem"],
                      "点名不是 CLI 那句话的形状：%r" % (carrier["problem"],))
        self.assertTrue(any(line.startswith("[WARN] motion_edit.source_not_reproducible")
                            for line in log_lines(data)),
                        "装载日志里没有那条 WARN（结论没留在会话里）：%r" % (log_lines(data),))

    def test_write_back_names_it_loudly_and_still_saves(self):
        """★ 票面 (i) 的核心 ★：写回撞上「不可复现」必须点名，**但不许拒绝保存**。"""
        proc, data = gizmo_dump("carrier-write", self.model, self.cam, CAM_EDIT)
        self.assertEqual(proc.returncode, 0,
                         "GUI **不**拒绝保存（与 CLI 的 execute 有意不同）：rc 必须是 0，拿到 %d\n%s"
                         % (proc.returncode, text_of(proc)))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        edits = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")]
        self.assertEqual(len(edits), 1, "这一次运行应当只有一条编辑请求：%r" % (data["results"],))
        edit = edits[0]
        # ① 保存照旧（这是与 CLI 的**有意**差别：CLI 对同一份文件拒绝，见 docs §19.2）。
        self.assertEqual(edit["status"], "ok", "写回被拒绝了？%r" % (edit,))
        self.assertTrue(edit["ok"], "%r" % (edit,))
        self.assertTrue(edit["wrote_edit"], "编辑数据一个字节都没变：%r" % (edit,))
        self.assertGreater(edit["product_bytes"], 0, "产品字节没编出来：%r" % (edit,))
        # ② 但**不许静默**：缝必须点名（首差偏移 + 两个长度），而且这句话要进结果 JSON。
        self.assertTrue(edit["carrier_checked"], "缝没拿到会话那份自检结论：%r" % (edit,))
        self.assertTrue(edit["carrier_not_reproducible"], "不可复现却没被点名：%r" % (edit,))
        problem = edit["carrier_problem"]
        self.assertIn("motion_edit.source_not_reproducible", problem, "%r" % (problem,))
        for number in (str(CAM_REENCODED_BYTES), str(CAM_SOURCE_BYTES), str(CAM_FIRST_DIFFERENCE)):
            self.assertIn(number, problem, "点名里缺数字 %s：%r" % (number, problem))
        self.assertIn("does NOT refuse", problem,
                      "没有写明「GUI 不拒绝保存」这条有意差别：%r" % (problem,))
        # ③ 同一句话必须也**打在控制台上**（人看得见的地方，不只是 JSON 里）。
        self.assertIn("motion_edit.source_not_reproducible", text_of(proc),
                      "控制台上没有那条点名（静默写回）：%s" % text_of(proc))

    def test_reproducible_write_back_is_not_noisy(self):
        """正控的另一半：可复现时写回**不许**喊「不可复现」（不然这条守卫就成了噪声）。"""
        proc, data = gizmo_dump("carrier-write-prototype", self.model, self.source,
                                "setkey:%s:0:1,2,3:0,0,0,1" % self.bone)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        edit = [r["edit"] for r in data["results"] if r.get("edit", {}).get("attempted")][0]
        self.assertEqual(edit["status"], "ok", "%r" % (edit,))
        self.assertTrue(edit["carrier_checked"], "缝没拿到会话那份自检结论：%r" % (edit,))
        self.assertFalse(edit["carrier_not_reproducible"], "可复现的文件被点名成不可复现：%r" % (edit,))
        self.assertIn("motion_edit.carrier", edit["carrier_problem"], "%r" % (edit,))


class LiveEndBoundaryTest(unittest.TestCase):
    """(ii) 末帧 = **活**范围：数据路径（advance/go_to）与控件路径（tick）都跟它走。"""

    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.tail = TAIL_MOTION

    def test_play_refused_only_outside_the_live_end(self):
        """注入之后活范围 620 -> 615：播到 616 必须点名（点两个末帧）；不注入时同一段是绿的。"""
        proc_clean, data_clean = timeline_dump("live-clean-play", self.model, self.tail,
                                               "--timeline-play", "614-616")
        self.assertEqual(proc_clean.returncode, 0,
                         "没有编辑时活范围 == 装载记录，这段播放本来就该是绿的：%s" % text_of(proc_clean))
        self.assertEqual(data_clean["end_frame"], data_clean["live_end_frame"],
                         "没有编辑时两个末帧必须相同：end=%r live=%r"
                         % (data_clean["end_frame"], data_clean["live_end_frame"]))
        proc, data = timeline_dump("live-shrunk-play", self.model, self.tail,
                                   "--timeline-play", "614-616", env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 1,
                         "注入让活范围缩到 615，播放还必须点名拒绝第 616 帧：%s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("播放越过了最后一帧", text, text)
        self.assertIn("end=615", text, "点名里没有**活**末帧：%s" % text)
        self.assertIn("装载记录是 620", text, "点名里没有装载记录（诊断那一份）：%s" % text)
        self.assertIsNotNone(data, "红的时候 JSON 必须留着（它就是「红在哪」的字据）")
        self.assertEqual(data["end_frame"], 620, "装载记录不许被注入改掉：%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "活范围应当是 615：%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2,
                         "注入必须走**唯一的写回缝**（会话的编辑记录 +2），不是直接改数据：%r"
                         % (data["edit_records_after"],))
        self.assertTrue(any("MMDM_TIMELINE_SHRINK_LAST_FRAME" in line and "测试注入" in line
                            for line in log_lines(data)),
                        "注入生效时没有一行点名「这是测试注入」（必须响亮）：%r" % (log_lines(data),))
        self.assertTrue(any("timeline_end 620 -> 615" in line for line in log_lines(data)),
                        "日志里没有活范围的重算记录：%r" % (log_lines(data),))

    def test_scrub_refused_only_outside_the_live_end(self):
        """擦洗那一半：末帧也是**活**范围（越界的擦洗不许静默夹取 —— 票 15 的那条纪律，
        换的只是「末帧」的定义）。"""
        proc_clean, data_clean = timeline_dump("live-clean-scrub", self.model, self.tail,
                                               "--timeline-scrub", "616")
        self.assertEqual(proc_clean.returncode, 0,
                         "没有编辑时活范围 == 装载记录，616 在范围里：%s" % text_of(proc_clean))
        self.assertEqual(data_clean["live_end_frame"], 620, "%r" % (data_clean["live_end_frame"],))
        proc, data = timeline_dump("live-shrunk-scrub", self.model, self.tail,
                                   "--timeline-scrub", "616", env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 1,
                         "注入让活范围缩到 615，擦洗到 616 必须点名（不许静默夹取）：%s"
                         % text_of(proc))
        text = text_of(proc)
        self.assertIn("不在 [start, end]", text, text)
        self.assertIn("[start, end] = [0, 615]", text, "点名里的 end 不是**活**范围：%s" % text)
        self.assertIn("装载记录是 620", text, "点名里没有装载记录（诊断那一份）：%s" % text)
        self.assertIsNotNone(data, "红的时候 JSON 必须留着（它就是「红在哪」的字据）")
        self.assertEqual(data["end_frame"], 620, "装载记录不许被注入改掉：%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "活范围应当是 615：%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2, "注入必须走唯一的写回缝：%r"
                         % (data["edit_records_after"],))

    def test_probe_play_stops_at_the_live_end(self):
        """★ 票面 (ii) 的核心 ★：控件那条路的播放到**活**范围的末帧必须暂停，绝不超过它。"""
        proc, data = timeline_dump("live-dump", self.model, self.tail, "--timeline-scrub", "0",
                                   env={SHRINK: "1"})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["live_end_frame"], 615, "%r" % (data["live_end_frame"],))
        self.assertEqual(data["edit_records_after"], 2, "注入必须走唯一的写回缝：%r"
                         % (data["edit_records_after"],))
        probe = run_gui("--timeline-probe", "--model", self.model, "--motion", self.tail,
                        "--timeline-scrub", "614", env={SHRINK: "1"})
        self.assertEqual(probe.returncode, 0, text_of(probe))
        states = panel_states(text_of(probe))
        self.assertGreaterEqual(len(states), 6, "探针的每一步都要有一行 report：%r" % (text_of(probe),))
        for state in states:
            self.assertEqual(state["end"], "615",
                             "面板的末帧不是**活**范围（还是装载记录？）：%r" % (state,))
            self.assertEqual(state["load_end"], "620",
                             "装载记录必须仍然看得见（诊断）：%r" % (state,))
            self.assertLessEqual(int(state["frame"]), 615,
                                 "播放越过了活范围（跑到没有键的帧上）：%r" % (state,))
        frames = [int(state["frame"]) for state in states]
        playing = [state["playing"] for state in states]
        self.assertIn(615, frames, "播放根本没走到活范围的末帧：%r" % (frames,))
        self.assertEqual(max(frames), 615, "播放越过了活范围：%r" % (frames,))
        arrived = frames.index(615)
        self.assertEqual(playing[arrived], "1",
                         "到达末帧之前应当还在播：%r / %r" % (frames, playing))
        # 票 15 的纪律没变：**下一滴答**才暂停（游标留在末帧，不回绕、不越界）。
        self.assertEqual(playing[arrived + 1], "0",
                         "播放到活范围的末帧必须暂停：%r / %r" % (frames, playing))
        self.assertTrue(all(state == "0" for state in playing[arrived + 1:]),
                        "暂停之后不许再推进（也不许回绕）：%r / %r" % (frames, playing))
        self.assertTrue(any("timeline_end 620 -> 615" in line for line in log_lines(data)),
                        "日志里没有活范围的重算记录：%r" % (log_lines(data),))

    def test_probe_without_the_injection_keeps_the_record_end(self):
        """正控：没有编辑时面板的两个末帧相同（旧语义在「没有编辑」这一侧一个字都没变）。"""
        probe = run_gui("--timeline-probe", "--model", self.model, "--motion", self.tail,
                        "--timeline-scrub", "614")
        self.assertEqual(probe.returncode, 0, text_of(probe))
        states = panel_states(text_of(probe))
        self.assertGreaterEqual(len(states), 6, "%r" % (text_of(probe),))
        for state in states:
            self.assertEqual(state["end"], "620", "%r" % (state,))
            self.assertEqual(state["load_end"], "620", "%r" % (state,))
        frames = [int(state["frame"]) for state in states]
        self.assertIn(616, frames, "没有注入时播放不该被 615 挡住（活范围 == 装载记录 620）：%r" % (frames,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
