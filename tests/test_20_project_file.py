#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 20：**最小工程文件** —— 存/读的判据（正控 + 会失败的路）。

票面的五条 Checklist 与四条硬要求逐条落到这里（编号见各用例的 docstring）：

  * **存 -> 读 -> 再存逐字节相同**（Python 自己读盘算 sha256，不是实现自述）；
  * **动作里的键逐位保住**：Python **独立解析**源 VMD，定出「内部表示装不下、必须留原字节」的那些
    记录（入库样机：64 字节插值块 99/111、名字段 2/111），再逐条与工程文件里的 hex 对账；
  * **max_frame / 时间轴末帧是派生量**：文件里的 end/end_live 只是**装载记录**，装载之后从**键**重算
    —— 构造「文件记录 != 真实末帧」的两个方向（记录偏大 / 偏小）都必须落在**活值**上；
  * **图那格**：不透明 blob 逐字节往返（== 独立生产者 ik_graph_from_model 建出来的 .ikgraph），
    换错模型装载**点名拒绝**；
  * **撤销栈**：save **不是**可撤销动作（写盘前后 depth / cursor / 栈顶字节逐位不变），
    load = 新会话 ⇒ **空栈**；
  * 工程文件**不出现在导出面**：删掉它，交付的 PMX + VMD 依然完整（源资产一个字节没变、
    交付产物与它在不在无关）。

独立生产者（判据不靠实现自述）：
  * Python 自己的 VMD 段解析器（字段宽度写死；读不到底就判红 —— 判据的地基）；
  * Python 的 json + hashlib（sha256 自己算）；
  * 命令行 **ik_graph_from_model**（建图）与 **motion_set_key**（交付产物）。

跑法：<python> tests/run_all.py --pattern "test_20_*.py"（或 cmd //c tools\test.bat）。
"""
import json
import os
import shutil
import struct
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

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

from test_13_gui_shell import gui_environment, text_of  # noqa: E402
from ground_truth import require_miku  # noqa: E402

TMP = os.path.join(ROOT, "build", "test-tmp", "t20-project-file")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
LEG_PMX = os.path.join(FIXTURES, "single-leg-ik.pmx")
LEG_VMD = os.path.join(FIXTURES, "single-leg-ik.vmd")
OTHER_PMX = os.path.join(FIXTURES, "append-chain.pmx")
# ★ 票 55b ★：源动作改读**入库样机** shrinkable-tail.vmd（原来读 .dsh/ground/ 下的第三方动作）。
# 它为什么够用（实测）：111 条骨键 / 12 条骨轨 + 1 条名字段非法轨 / **2 条名字段不是合法 CP932**
# （帧 605/608）/ 99 条非规范插值块 / 1 条形态键（帧 615）/ IK 关在 610（不在末帧）/ 末帧 620 上只有
# 两条骨键（センター / 頭）⇒ 删掉它们之后活范围真的从 620 缩到 615。
SHIPPED_SOURCE = os.path.join(FIXTURES, "shrinkable-tail.vmd")
# 会改变本文件判定的环境变量：每个用例都**显式清掉**（不显式清环境时「本机绿」证明不了什么）。
INJECTIONS = ("MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS",
              "MMDM_RESTORE_BYPASS", "MMDM_TAKEOVER_BYPASS", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT")
SHRINK = {"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"}
# 一次真实编辑（票 36/33 的注入）删掉的骨键条数：入库样机的末帧 620 上有**两条**骨键
SHRINK_DELETED = 2

# ---------------------------------------------------------------- VMD 独立解析器

BONE_STRIDE = 111
MORPH_STRIDE = 23
CAMERA_STRIDE = 61


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def sha256_of(path):
    return hashing.sha256_bytes(read_bytes(path))


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def vmd_sections(path):
    """**自己**按字段宽度解析一份 VMD（不调项目里的任何东西）。

    读不到底就 assert 失败 —— 判据的地基（解析器读错了，「逐位保住」这句话就没有意义）。
    """
    data = read_bytes(path)
    offset = 30
    model_field = data[offset:offset + 20]
    offset += 20
    bones = []
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    for index in range(count):
        raw = data[offset:offset + BONE_STRIDE]
        offset += BONE_STRIDE
        frame, = struct.unpack_from("<I", raw, 15)
        bones.append({
            "index": index,
            "name_field": raw[0:15],
            "frame": frame,
            "translation": struct.unpack_from("<3f", raw, 19),
            "rotation": struct.unpack_from("<4f", raw, 31),
            "block": raw[47:111],
        })
    morphs = []
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    for index in range(count):
        raw = data[offset:offset + MORPH_STRIDE]
        offset += MORPH_STRIDE
        frame, = struct.unpack_from("<I", raw, 15)
        weight, = struct.unpack_from("<f", raw, 19)
        morphs.append({"index": index, "name_field": raw[0:15], "frame": frame, "weight": weight})
    cameras = []
    count, = struct.unpack_from("<I", data, offset)
    offset += 4
    for index in range(count):
        raw = data[offset:offset + CAMERA_STRIDE]
        offset += CAMERA_STRIDE
        frame, = struct.unpack_from("<I", raw, 0)
        cameras.append({"index": index, "frame": frame})
    lights, = struct.unpack_from("<I", data, offset)
    offset += 4 + lights * 28
    shadows, = struct.unpack_from("<I", data, offset)
    offset += 4 + shadows * 9
    ik_count, = struct.unpack_from("<I", data, offset)
    offset += 4
    ik = []
    for _ in range(ik_count):
        frame, visible, links = struct.unpack_from("<IBi", data, offset)
        # 表示枠一条 = 4 帧 + 1 显示 + 4 链节数 + 链节数 ×（20 字节名字 + 1 字节开/关）—— 与
        # io/vmd_file.cpp 的 IK 段布局同一条。★ 票 55b 修正 ★：这里原来按 6 字节/链节走，只有
        # 「源动作一条 IK 键都没有」时才碰巧读到底；换到带 IK 段的入库样机之后那条自校验（offset ==
        # len(data)）当场红 —— 修的是解析器，判据一个字没动。
        offset += 9 + links * 21
        ik.append({"frame": frame, "enabled": bool(visible)})
    assert offset == len(data), ("VMD 段读不到底：%s（读了 %d / 共 %d 字节）—— 独立解析器错了，"
                                 "后面的对账都不算数" % (path, offset, len(data)))
    return {"model_field": model_field, "bones": bones, "morphs": morphs, "cameras": cameras, "ik": ik}


def true_last_frame(sections):
    """真实末帧（**从键**算，与实现无关）：骨/形态/相机/表示枠帧号的最大值；全空 = 0。"""
    frames = [row["frame"] for row in sections["bones"]]
    frames += [row["frame"] for row in sections["morphs"]]
    frames += [row["frame"] for row in sections["cameras"]]
    frames += [row["frame"] for row in sections["ik"]]
    return max(frames) if frames else 0


def canonical_interpolation_block(block):
    """64 字节插值块的**规范形状**（16 个主值 + 其余为 0 的滑窗布局；票 25 的布局，Python 自己写）。

    只有 16 个位置是「参数」：通道 c 的 (x1,y1,x2,y2) 落在 c*16 + {0,4,8,12}。别的 48 个位置在规范块里
    是 0 —— 真实产物在这 48 个位置上带了非零字节（本文件的入库样机 99/111），那些记录**必须**留原字节。
    """
    curves = [tuple(block[ch * 16 + k] for k in (0, 4, 8, 12)) for ch in range(4)]
    xx1, yx1, zx1, rx1 = (c[0] for c in curves)
    xy1, yy1, zy1, ry1 = (c[1] for c in curves)
    xx2, yx2, zx2, rx2 = (c[2] for c in curves)
    xy2, yy2, zy2, ry2 = (c[3] for c in curves)
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    out = []
    for row in rows:
        out.extend(row)
    return bytes(out)


def cp932_decodes(field15):
    """名字段（15 字节，NUL 之后是残串）的语义部分能不能用 CP932 解出来。

    ★ 为什么用这一条而不是「规范重建 != 原字节」 ★：实测（那份第三方动作见证）Python 的 cp932 编解码与 nanoem 的
    Win32 映射**不是同一张表** —— 记录 24/25 的 15 字节在 Python 里「解出来再编回去」会变（所以按那条
    规则本该留原字节），而 nanoem 的映射能逐字节回去（所以实现**不留**）。两者一致的那条判据是
    「严格解码失败 ⇒ 必须留原字节」，本文件的断言用它。
    """
    semantic = field15.split(b"\x00")[0]
    try:
        semantic.decode("cp932")
    except UnicodeDecodeError:
        return False
    return True


# ---------------------------------------------------------------- 运行

def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 900)
    extra = kwargs.pop("env", None) or {}
    cwd = kwargs.pop("cwd", ROOT)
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
                          errors="replace", timeout=timeout, cwd=cwd, env=env)


def run_cli(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 900)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺独立生产者 %s；补：cmd //c tools\\build.bat" % CLI)
    env = dict(os.environ)
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def gui_dump(name, *argv, **kwargs):
    """跑一次 --timeline-dump。返回 (proc, JSON 或 None, dump 路径)（红的时候 JSON 也要留下 —— 字据）。"""
    path = work(name + ".json")
    proc = run_gui("--timeline-dump", path, *argv, **kwargs)
    data = None
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    return proc, data, path


def project_text(path):
    return read_bytes(path).decode("utf-8")


def load_project(path):
    """读一份工程文件（Python 的 json）。

    ★ parse_int=float 是有意的 ★：写出去的是 %.9g 的 float32，-0 写成 "-0"（Python 的 json 会把
    "-0" 读成 int 0，把符号吃掉）⇒ 逐位对账必须先把它读成 float("-0")。
    """
    with open(path, encoding="utf-8") as handle:
        return json.loads(handle.read(), parse_int=float, parse_float=float)


def project_bone_keys(doc):
    """工程文件里**扁平**的骨键：{file_record: key}（键自带它在源 VMD 骨段里的下标）。"""
    out = {}
    for track in doc["scene"]["models"][0]["motion"]["bone_tracks"]:
        for key in track["keys"]:
            out[int(key["file_record"])] = key
    return out


def project_morph_keys(doc):
    out = {}
    for track in doc["scene"]["models"][0]["motion"]["morph_tracks"]:
        for key in track["keys"]:
            out[int(key["file_record"])] = key
    return out


def patch_json(source, target, mutate):
    """按 JSON 改一份工程文件（写出去时保持 LF：有一条判据是逐字节比较）。"""
    with open(source, encoding="utf-8") as handle:
        doc = json.load(handle)
    mutate(doc)
    with open(target, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, ensure_ascii=False, indent=2)
    return target


def relative_reference(target_path, project_path):
    rel = os.path.relpath(target_path, os.path.dirname(project_path))
    return rel.replace("\\", "/")


# ---------------------------------------------------------------- 共用的两份工程文件

class ProjectFixture(unittest.TestCase):
    """本文件共用的两份工程文件（setUpClass 各造一次；用例只读它们）。"""

    @classmethod
    def setUpClass(cls):
        cls.model = require_miku()
        cls.source = SHIPPED_SOURCE
        shutil.rmtree(TMP, ignore_errors=True)
        os.makedirs(TMP, exist_ok=True)
        # ① 未编辑：--model/--motion 直接存成工程文件
        cls.basic = os.path.join(TMP, "basic.project.json")
        proc, data, _ = gui_dump("basic", "--model", cls.model, "--motion", cls.source, "--profile", "none",
                                 "--timeline-scrub", "0", "--project-save", cls.basic)
        if proc.returncode != 0 or data is None:
            raise AssertionError("造不出「未编辑」的工程文件：\n%s" % text_of(proc))
        cls.basic_dump = data
        # ② 编辑过：$MMDM_TIMELINE_SHRINK_LAST_FRAME=1 走**唯一写回缝**删掉末帧上的骨键（一次真实编辑），
        #    把编辑后的动作连同产品字节一起留下来。
        cls.edited = os.path.join(TMP, "edited.project.json")
        cls.edited_product = os.path.join(TMP, "edited-product.vmd")
        proc, data, _ = gui_dump("edited", "--model", cls.model, "--motion", cls.source, "--profile", "none",
                                 "--timeline-scrub", "0", "--project-save", cls.edited,
                                 "--project-write-motion", cls.edited_product, env=SHRINK)
        if proc.returncode != 0 or data is None:
            raise AssertionError("造不出「编辑过」的工程文件：\n%s" % text_of(proc))
        cls.edited_dump = data


class ProjectRoundTripTest(ProjectFixture):

    def test_save_load_save_is_byte_identical(self):
        """票面 Checklist 4 的前半：**存 -> 读 -> 再存，逐字节相同**（sha256 由 Python 自己算）。

        会失败的路：读回来之后写出去的字节漂了（未知字段被丢掉、浮点精度退化、引用重算成另一个字符串）
        ⇒ 两个 sha256 不同，当场红。
        """
        again = work("round-trip.project.json")
        proc, data, _ = gui_dump("round-trip", "--project-load", self.basic, "--timeline-scrub", "0",
                                 "--project-save", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        first, second = sha256_of(self.basic), sha256_of(again)
        self.assertEqual(first, second,
                         "存 -> 读 -> 再存 不是逐字节相同：\n  第一份 %s\n  第二份 %s\n%s"
                         % (first, second, text_of(proc)))
        evidence = data["project"]
        # 实现自报的两个数与 Python 自己算的对得上（对账，不是自证）
        self.assertTrue(evidence["loaded"], "装载路径没有把 loaded 记上：%r" % (evidence,))
        self.assertTrue(evidence["saved"], "存盘路径没有把 saved 记上：%r" % (evidence,))
        self.assertEqual(evidence["document_bytes"], os.path.getsize(again), "%r" % (evidence,))
        self.assertEqual(evidence["document_sha256"], second, "%r" % (evidence,))
        self.assertEqual(evidence["load_format"], "mmdm.project/1", "%r" % (evidence,))
        # ★ 引用必须是**相对路径**（ADR-0006：工程可整体移动）★
        doc = load_project(self.basic)
        reference = doc["scene"]["models"][0]["reference"]
        self.assertFalse(os.path.isabs(reference), "模型引用是绝对路径：%r" % (reference,))
        self.assertNotIn("\\", reference, "引用里有反斜杠（应当是 '/' 分隔）：%r" % (reference,))
        self.assertTrue(reference.endswith("miku.pmx"), "%r" % (reference,))

    def test_evaluation_is_bit_identical_after_the_round_trip(self):
        """票面 Checklist 4 的后半：**读入后求值结果与存之前逐位相同**（两个进程 + Python 比指纹）。

        会失败的路：装载时把动作/实例变换/相机轨装丢一件（指纹就会不同）。
        """
        frames = "0,4,7"
        proc_a, data_a, _ = gui_dump("eval-before", "--model", self.model, "--motion", self.source,
                                     "--profile", "none", "--timeline-scrub", frames)
        self.assertEqual(proc_a.returncode, 0, text_of(proc_a))
        proc_b, data_b, _ = gui_dump("eval-after", "--project-load", self.basic, "--timeline-scrub", frames)
        self.assertEqual(proc_b.returncode, 0, text_of(proc_b))
        self.assertIsNotNone(data_a)
        self.assertIsNotNone(data_b)
        self.assertEqual(len(data_a["requests"]), 3, "%r" % (data_a["requests"],))
        for before, after in zip(data_a["requests"], data_b["requests"]):
            self.assertEqual(before["frame"], after["frame"])
            for field in ("fingerprint", "bone_sha256", "world_sha256", "local_sha256", "vertex_sha256",
                          "normal_sha256", "pose_sha256"):
                self.assertEqual(before["frames"][field], after["frames"][field],
                                 "第 %d 帧的 %s 在存读之后变了：%s -> %s"
                                 % (before["frame"], field, before["frames"][field], after["frames"][field]))
            self.assertEqual(before["camera"]["eye"], after["camera"]["eye"], "会话相机变了")
            self.assertEqual(before["camera"]["matrix_sha256"], after["camera"]["matrix_sha256"],
                             "会话相机矩阵变了")
        # 装载记录（起止帧 / 帧缓存 / 会话选项）真的来自文件 ⇒ 与存盘那次一致
        self.assertEqual(data_a["start_frame"], data_b["start_frame"])
        self.assertEqual(data_a["end_frame"], data_b["end_frame"])
        # ★ 会话选项必须真的来自文件（实现踩过的坑：物理接缝那一读的是命令行的 request ⇒ 这里红）★
        self.assertEqual(data_b["profile"], "none", "装载后 profile 不是文件里的 none：%r" % (data_b["profile"],))
        self.assertEqual(data_b["profile_origin"], "null-stepper",
                         "装载后的物理接缝不是空步进器：%r" % (data_b["profile_origin"],))
        log_text = "\n".join(data_b["log"])
        self.assertIn("profile 'none'", log_text,
                      "装载日志里没有「空步进器」那条记账：\n%s" % log_text)

    def test_the_edited_motion_itself_is_in_the_file(self):
        """硬要求 1：工程文件承载**编辑后的动作本身**（不是只存 VMD 路径 —— GUI 从不写源 VMD）。

        判据（独立生产者）：Python 自己解析两份 VMD —— 编辑过的产品里末帧 620 上一条骨键都不剩，
        而源文件里有；而工程文件**装载回来**再编码出来的产品与编辑后那份**逐字节相同**。
        会失败的路：文件里只记了 motion_source 而不内嵌动作 ⇒ 装载回来的是**源**动作（620 上的键还在）。
        """
        sections_source = vmd_sections(self.source)
        sections_edited = vmd_sections(self.edited_product)
        self.assertGreater(len([b for b in sections_source["bones"] if b["frame"] == 620]), 0,
                           "源文件的末帧 620 上没有骨键 —— 这个例子构造不出「删掉末帧的键」")
        self.assertEqual([b for b in sections_edited["bones"] if b["frame"] == 620], [],
                         "编辑后的产品里末帧 620 上还有骨键（编辑没生效？）")
        self.assertEqual(len(sections_source["bones"]) - len(sections_edited["bones"]), SHRINK_DELETED,
                         "删掉的骨键条数与票 36 的实测不符：%d vs %d"
                         % (len(sections_source["bones"]), len(sections_edited["bones"])))
        # 工程文件里那份动作的条数 == 编辑后产品的条数（两边都是 Python 数出来的）
        doc = load_project(self.edited)
        self.assertEqual(len(project_bone_keys(doc)), len(sections_edited["bones"]),
                         "工程文件里的骨键条数与编辑后的产品不一致")
        again = work("edited-product-2.vmd")
        proc, data, _ = gui_dump("edited-load", "--project-load", self.edited, "--timeline-scrub", "0",
                                 "--project-write-motion", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(sha256_of(again), sha256_of(self.edited_product),
                         "从工程文件装载回来再编码的产品与编辑后那份不同：\n%s" % text_of(proc))
        self.assertNotEqual(sha256_of(again), sha256_of(self.source), "产品等于源文件 ⇒ 编辑丢了")
        # 两值并存（票 36 的口径）：装载记录 = 620，活值 = 615（从键重算；落在形态段那一帧）
        self.assertEqual(data["end_frame"], 620, "装载记录变了：%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], 615, "活末帧不是从键重算出来的：%r" % (data["live_end_frame"],))
        self.assertEqual(data["live_max_frame"], 615, "%r" % (data["live_max_frame"],))
        self.assertEqual(data["project"]["motion_reference"], relative_reference(self.source, self.edited),
                         "源动作的引用没记（诊断字段）：%r" % (data["project"],))

    def test_the_source_bytes_come_back_from_the_project(self):
        """硬要求 3 的正控：未编辑的动作经工程文件往返之后**逐字节**等于源文件（12508 字节）。

        这条是「编辑数据逐位回到过去」在**跨存盘**上的形态；载体自检（票 36）在装载时给出同一句话。
        """
        exported = work("from-project.vmd")
        proc, data, _ = gui_dump("export", "--project-load", self.basic, "--timeline-scrub", "0",
                                 "--project-write-motion", exported)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(sha256_of(exported), sha256_of(self.source),
                         "工程文件 -> VMD 的字节与源文件不同：\n%s" % text_of(proc))
        self.assertEqual(os.path.getsize(exported), os.path.getsize(self.source))
        self.assertTrue(data["carrier"]["checked"], "装载工程文件时没跑载体自检：%r" % (data["carrier"],))
        self.assertTrue(data["carrier"]["matches_source"], "%r" % (data["carrier"],))

    def test_raw_records_survive_bit_for_bit(self):
        """硬要求 3：raw_name_field / raw_interpolation / file_record 那份字节级信息逐位保住。

        独立生产者 = 本文件自己的 VMD 解析器：
          * 64 字节插值块：Python 按票 25 的布局算出「规范形状」，凡是与规范块不同的记录（入库样机 = 99）
            **必须**在工程文件里带 raw_interpolation，且 hex **逐字节**等于源文件那 64 字节；带 raw 的
            记录集合必须与 Python 算出来的集合**完全相等**（多一条少一条都红）；
          * 名字段：CP932 严格解码失败的记录（入库样机 = 2）**必须**带 raw_name_field，且逐字节相等；
          * frame / translation / rotation：按 JSON 的 %.9g 文本逐位对回源文件的字节（含 -0）。
        会失败的路：写工程文件时把 raw_* 丢掉（或写成「规范重建」）⇒ 前两组断言红。
        """
        sections = vmd_sections(self.source)
        doc = load_project(self.basic)
        flat = project_bone_keys(doc)
        self.assertEqual(len(flat), len(sections["bones"]), "工程文件里的骨键条数不等于源文件")
        expect_raw_interp = set()
        expect_raw_name = set()
        for row in sections["bones"]:
            if canonical_interpolation_block(row["block"]) != row["block"]:
                expect_raw_interp.add(row["index"])
            if not cp932_decodes(row["name_field"]):
                expect_raw_name.add(row["index"])
        self.assertEqual(len(expect_raw_interp), 99, "Python 算出来的「块非规范」记录数不是 99")
        self.assertEqual(len(expect_raw_name), 2, "Python 算出来的「名字段解码失败」记录数不是 2")
        got_raw_interp = {i for i, key in flat.items() if "raw_interpolation" in key}
        got_raw_name = {i for i, key in flat.items() if "raw_name_field" in key}
        self.assertEqual(got_raw_interp, expect_raw_interp,
                         "带 raw_interpolation 的记录集合与 Python 算出来的不一致：多 %r 少 %r"
                         % (sorted(got_raw_interp - expect_raw_interp),
                            sorted(expect_raw_interp - got_raw_interp)))
        self.assertEqual(got_raw_name, expect_raw_name,
                         "带 raw_name_field 的记录集合与 Python 算出来的不一致：多 %r 少 %r"
                         % (sorted(got_raw_name - expect_raw_name), sorted(expect_raw_name - got_raw_name)))
        bad = []
        for row in sections["bones"]:
            key = flat[row["index"]]
            if struct.pack("<I", int(key["frame"])) != struct.pack("<I", row["frame"]):
                bad.append((row["index"], "frame"))
            if struct.pack("<3f", *key["translation"]) != struct.pack("<3f", *row["translation"]):
                bad.append((row["index"], "translation", key["translation"], row["translation"]))
            if struct.pack("<4f", *key["rotation"]) != struct.pack("<4f", *row["rotation"]):
                bad.append((row["index"], "rotation", key["rotation"], row["rotation"]))
            if "raw_interpolation" in key:
                if bytes.fromhex(key["raw_interpolation"]) != row["block"]:
                    bad.append((row["index"], "raw_interpolation 的字节与源文件不同"))
            if "raw_name_field" in key:
                if bytes.fromhex(key["raw_name_field"]) != row["name_field"]:
                    bad.append((row["index"], "raw_name_field 的字节与源文件不同"))
        self.assertEqual(bad, [], "逐位对账失败：%r" % (bad[:6],))
        # 形态段（入库样机 1 条）同一把尺子
        morphs = project_morph_keys(doc)
        self.assertEqual(len(morphs), len(sections["morphs"]), "工程文件里的形态键条数不等于源文件")
        morph_bad = []
        for row in sections["morphs"]:
            key = morphs[row["index"]]
            if struct.pack("<I", int(key["frame"])) != struct.pack("<I", row["frame"]):
                morph_bad.append((row["index"], "frame"))
            if struct.pack("<f", key["weight"]) != struct.pack("<f", row["weight"]):
                morph_bad.append((row["index"], "weight"))
        self.assertEqual(morph_bad, [], "%r" % (morph_bad[:6],))
        # 源动作的模型名字段（入库样机头里那份：内容豊富）也必须带过来
        self.assertEqual(doc["scene"]["models"][0]["motion"]["target_model_name"], "内容豊富")
        # 实现自报的读出量（供人对照；判据在上面那一套里）——
        # ★ 用**未编辑**那一跑的数（编辑那一跑删掉的 2 条里也有带 raw 的记录：111→109 键、99→97）
        evidence = self.basic_dump["project"]
        self.assertEqual(evidence["bone_keys"], len(sections["bones"]))
        self.assertEqual(evidence["morph_keys"], len(sections["morphs"]))
        self.assertEqual(evidence["raw_interpolations"], len(expect_raw_interp), "%r" % (evidence,))
        self.assertEqual(evidence["raw_name_fields"], len(expect_raw_name), "%r" % (evidence,))
        print("[t20] 原字节那类记录：raw_interpolation %d 条 %r...、raw_name_field %d 条 %r"
              % (len(expect_raw_interp), sorted(expect_raw_interp)[:4], len(expect_raw_name),
                 sorted(expect_raw_name)))

    def test_save_is_not_an_undoable_action(self):
        """票 17 的欠账：**save 不是可撤销动作** —— 写盘前后 depth / cursor / 栈顶字节逐位不变。

        两个见证：① 存盘那一刻夹住量一遍（before/after 四段）；② 同样一次编辑**不存盘**跑一遍，
        栈顶 sha256 必须一样（说明那个非空栈是真的，不是自报）。
        会失败的路：把保存当成一步可撤销动作（推一条记录 / 清空栈）⇒ 两个数不同，当场红。
        """
        saved = work("save-stack.project.json")
        proc, data, _ = gui_dump("save-stack", "--model", self.model, "--motion", self.source, "--profile",
                                 "none", "--timeline-scrub", "0", "--project-save", saved, env=SHRINK)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        evidence = data["project"]
        self.assertEqual(evidence["stack_depth_before"], 1,
                         "存盘前栈深度不是 1（这次编辑没有进栈？）：%r" % (evidence,))
        self.assertEqual(evidence["stack_depth_after"], evidence["stack_depth_before"],
                         "存盘把栈深度改了：%r -> %r" % (evidence["stack_depth_before"],
                                                        evidence["stack_depth_after"]))
        self.assertEqual(evidence["stack_cursor_after"], evidence["stack_cursor_before"], "%r" % (evidence,))
        self.assertEqual(evidence["stack_top_bytes_after"], evidence["stack_top_bytes_before"],
                         "存盘把栈顶字节改了：%r" % (evidence,))
        self.assertGreater(evidence["stack_top_bytes_before"], 0, "栈顶是空的 ⇒ 这条判据是空的")
        self.assertEqual(evidence["stack_top_sha256_after"], evidence["stack_top_sha256_before"])
        self.assertNotEqual(evidence["stack_top_sha256_before"], "")
        # ② 独立的第二次跑（不存盘）：栈顶的**现读**值与存盘那一刻的相同
        proc2, data2, _ = gui_dump("no-save-stack", "--model", self.model, "--motion", self.source,
                                   "--profile", "none", "--timeline-scrub", "0", env=SHRINK)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["undo_depth"], 1, "%r" % (data2["undo_depth"],))
        self.assertEqual(data2["undo_top_sha256"], evidence["stack_top_sha256_before"],
                         "同一次编辑在另一跑里的栈顶不同 ⇒ 这条（自报的）判据没有分辨力")
        self.assertEqual(data2["undo_top_bytes"], evidence["stack_top_bytes_before"])
        # ③ 栈**不进**工程文件：文档里找不到那条手势的名字，也没有 undo 这一层
        text = project_text(saved)
        self.assertNotIn("shrink-last-frame-keys", text,
                         "工程文件里出现了撤销栈那条手势的名字 ⇒ 栈被写进文件了")
        self.assertNotIn("\"undo\"", text, "工程文件里出现了 undo 这一层")
        self.assertTrue(evidence["saved"])

    def test_load_is_a_new_session_with_an_empty_stack(self):
        """票 17：**load = 新会话 ⇒ 空栈**。

        正控：同一个进程形状里，从 --model/--motion 打开并做同样一次编辑 ⇒ depth=1（读数有分辨力）；
        从工程文件打开 ⇒ depth / cursor / record_calls / 栈顶**全是 0/空**。
        """
        proc, data, _ = gui_dump("load-stack", "--project-load", self.edited, "--timeline-scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["undo_depth"], 0, "从工程文件装载之后栈不是空的：%r" % (data["undo_depth"],))
        self.assertEqual(data["undo_cursor"], 0)
        self.assertEqual(data["undo_record_calls"], 0)
        self.assertEqual(data["undo_top_bytes"], 0, "栈顶还有字节：%r" % (data["undo_top_bytes"],))
        self.assertEqual(data["undo_top_sha256"], "", "栈顶还有 sha256（空 = 没有栈顶，不是空串）")
        # 正控：同一个形状（--model/--motion）下那一次编辑把 depth 变成 1 —— 上面那几个 0 才有分辨力
        proc2, data2, _ = gui_dump("load-stack-control", "--model", self.model, "--motion", self.source,
                                   "--profile", "none", "--timeline-scrub", "0", env=SHRINK)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["undo_depth"], 1, "控制组没有非空栈 ⇒ 「load 之后是空栈」这句话是空的")
        self.assertNotEqual(data2["undo_top_sha256"], "")


    def test_a_missing_motion_source_is_named_not_silent(self):
        """motion_source 是**诊断引用**：引用的文件不在 ⇒ 装载照常（动作内嵌），但必须**点名**。

        两个见证：① dump 的 carrier.unchecked_reason（Python 自己读 JSON）；② 日志里那一行点名。
        会失败的路：静默跳过（reason 空）⇒ 这里红 —— 「没有结论」不许长得像「通过了」。
        正控：引用存在时 checked=true 且罚单为空（说明上面那几条不是「这台机器永远没有结论」）。
        """
        # ★ 这里必须**改文本**而不是 json.dump 回去 ★：Python 的 json 会把 -0 读成 int 0
        #   （见 load_project 的注释）⇒ json.dump 出去的动作会丢掉 -0 的符号，产品就不再逐字节
        #   等于源文件 —— 那条断言会红在**补丁**上，而不是红在被判定的那件事上。
        source = project_text(self.basic)
        reference = load_project(self.basic)["scene"]["models"][0]["motion_source"]
        needle = '"motion_source": "' + reference + '"'
        self.assertIn(needle, source, "工程文件里没有 motion_source 那一格（格式变了？）")
        patched = work("missing-source.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace(needle, '"motion_source": "../../ground/t20-does-not-exist.vmd"', 1))
        exported = work("missing-source-product.vmd")
        proc, data, _ = gui_dump("missing-source", "--project-load", patched, "--timeline-scrub", "0",
                                 "--project-write-motion", exported)
        self.assertEqual(proc.returncode, 0,
                         "引用的源文件不在就把工程文件也读不了了（它只是诊断引用）：\n%s" % text_of(proc))
        carrier = data["carrier"]
        self.assertFalse(carrier["checked"], "源文件不在却说自检跑过了：%r" % (carrier,))
        reason = carrier["unchecked_reason"]
        self.assertIn("motion_source", reason, "没有点名是哪个引用没有结论：%r" % (reason,))
        self.assertIn("t20-does-not-exist.vmd", reason, "没有点名那个找不到的文件：%r" % (reason,))
        self.assertIn("诊断", reason, "没有说清它只是诊断引用（不影响装载）：%r" % (reason,))
        self.assertIn("没有结论", reason, "%r" % (reason,))
        log_text = "\n".join(data["log"])
        self.assertIn("t20-does-not-exist.vmd", log_text, "日志里没有点名那个找不到的引用：\n%s" % log_text)
        # 不影响装载：内嵌的动作照样能编出来（逐字节 == 源文件，因为这份动作没编辑过）
        self.assertEqual(sha256_of(exported), sha256_of(self.source),
                         "少了一个**诊断引用**竟然影响了产品字节：\n%s" % text_of(proc))
        # 正控：引用存在时没有这张罚单
        proc2, data2, _ = gui_dump("source-control", "--project-load", self.basic, "--timeline-scrub", "0")
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertTrue(data2["carrier"]["checked"], "%r" % (data2["carrier"],))
        self.assertEqual(data2["carrier"]["unchecked_reason"], "", "%r" % (data2["carrier"],))


    def test_no_conclusion_is_always_named(self):
        """「没有结论」与「通过了」不许长得一样：三条**没有结论**的路都必须**点名**。

        ① 引用的源文件读不到（见上一条用例）；② 工程文件没记引用；③ 会话根本没有动作文件（--model 单跑）。
        三条都必须 checked=false **且** carrier.unchecked_reason 非空（点名是谁没有结论）。
        会失败的路：任何一条静默跳过（reason 空）⇒ 这里红。
        正控：引用的文件在 ⇒ checked=true 且那一格是空串（说明上面三条不是"这台机器永远没有结论"）。
        """
        # ③ --model 单跑（没有动作文件）
        proc, data, _ = gui_dump("no-motion-file", "--model", self.model, "--timeline-scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertFalse(data["carrier"]["checked"], "%r" % (data["carrier"],))
        self.assertIn("没有动作文件", data["carrier"]["unchecked_reason"], "%r" % (data["carrier"],))
        # ② 工程文件没记引用（只改那一格的**文本**，动作一个字节不动）
        source = project_text(self.basic)
        reference = load_project(self.basic)["scene"]["models"][0]["motion_source"]
        needle = '"motion_source": "' + reference + '"'
        self.assertIn(needle, source, "工程文件里没有 motion_source 那一格（格式变了？）")
        patched = work("no-reference.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace(needle, '"motion_source": ""', 1))
        proc2, data2, _ = gui_dump("no-reference", "--project-load", patched, "--timeline-scrub", "0")
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertFalse(data2["carrier"]["checked"], "%r" % (data2["carrier"],))
        self.assertIn("没有记源动作的引用", data2["carrier"]["unchecked_reason"], "%r" % (data2["carrier"],))
        # 正控：引用的文件在 ⇒ checked=true 且这一格空
        proc3, data3, _ = gui_dump("reference-ok", "--project-load", self.basic, "--timeline-scrub", "0")
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertTrue(data3["carrier"]["checked"], "%r" % (data3["carrier"],))
        self.assertEqual(data3["carrier"]["unchecked_reason"], "", "%r" % (data3["carrier"],))


class ProjectRecordHonestyTest(ProjectFixture):
    """硬要求 2：max_frame / 时间轴末帧是**派生量** —— 文件里的记录**不许**盖住重算出来的活值。"""

    def _patched_end(self, name, value):
        source = project_text(self.basic)
        needle = '"end": 620,'
        self.assertIn(needle, source, "工程文件里没有 end 那一格（格式变了？）")
        target = work(name + ".project.json")
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace(needle, '"end": %d,' % value, 1))
        return target

    def test_a_record_larger_than_the_truth_does_not_win(self):
        """文件记录 = 900（**大于**真实末帧）⇒ 装载后活值仍是 620（Python 自己数出来的）。

        会失败的路：装载时把 scene_.timeline.end 设成文件里的记录 ⇒ 活值变 900，当场红。
        """
        truth = true_last_frame(vmd_sections(self.source))
        self.assertEqual(truth, 620, "Python 数出来的真实末帧不是 620（源文件换了？）")
        patched = self._patched_end("end-hi", 900)
        proc, data, _ = gui_dump("end-hi", "--project-load", patched, "--timeline-scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["end_frame"], 900, "装载记录没被如实读进来：%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], truth, "活末帧被文件里的记录盖住了：%r" % (data,))
        self.assertEqual(data["live_max_frame"], truth, "max_frame 没有从键重算：%r" % (data,))
        self.assertEqual(data["project"]["record_end"], 900)
        self.assertEqual(data["project"]["live_end"], truth)
        # 越界判据跟**活**范围走：900 要被点名拒绝，620 可以擦
        proc2, _, _ = gui_dump("end-hi-scrub", "--project-load", patched, "--timeline-scrub", "900")
        self.assertNotEqual(proc2.returncode, 0,
                            "擦到 900 竟然成功了（越界判据跟的是记录值？）：\n%s" % text_of(proc2))
        self.assertIn("900", text_of(proc2), "拒绝里没有点名 900：\n%s" % text_of(proc2))
        self.assertIn("620", text_of(proc2), "拒绝里没有点名活值 620：\n%s" % text_of(proc2))
        proc3, _, _ = gui_dump("end-hi-scrub-ok", "--project-load", patched, "--timeline-scrub", "620")
        self.assertEqual(proc3.returncode, 0, "活范围内的 620 擦不了：\n%s" % text_of(proc3))

    def test_a_record_smaller_than_the_truth_does_not_clamp(self):
        """文件记录 = 12（**小于**真实末帧）⇒ 活值仍是 620，而且 620 仍然**擦得到**。

        会失败的路：把记录当上界 ⇒ 620 越界（这正是「记录盖住活值」的另一半）。
        """
        truth = true_last_frame(vmd_sections(self.source))
        patched = self._patched_end("end-lo", 12)
        proc, data, _ = gui_dump("end-lo", "--project-load", patched, "--timeline-scrub", str(truth))
        self.assertEqual(proc.returncode, 0,
                         "记录偏小把活范围夹住了（擦不到真实末帧）：\n%s" % text_of(proc))
        self.assertEqual(data["end_frame"], 12, "%r" % (data["end_frame"],))
        self.assertEqual(data["live_end_frame"], truth, "%r" % (data,))
        self.assertEqual(data["requests"][0]["frame"], truth)
        self.assertNotEqual(data["end_frame"], data["live_end_frame"],
                            "两个值相等 ⇒ 这个例子构造不出「记录 != 活值」")


class ProjectStartOptionTest(ProjectFixture):
    """起止那一格的两半：**start 是会话选项**（文件说了算），**end 仍是派生量**（从键重算）。"""

    def test_the_start_option_comes_from_the_file_and_the_end_is_still_recomputed(self):
        """文件里 start=5 ⇒ 装载后活窗口从 5 开始；末帧仍然是 620（记录偏小也不夹）。

        会失败的路：装载之后 start 还是命令行那个 0（物理接缝/时间轴那一读的是命令行的 request）
        ⇒ 第 4 帧擦得到、start_frame 是 0，当场红。
        """
        truth = true_last_frame(vmd_sections(self.source))
        source = project_text(self.basic)
        self.assertIn('"start": 0,', source, "工程文件里没有 start 那一格（格式变了？）")
        patched = work("start-5.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(source.replace('"start": 0,', '"start": 5,', 1))
        proc, data, _ = gui_dump("start-5", "--project-load", patched, "--timeline-scrub", "5,620")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["start_frame"], 5, "装载后 start 不是文件里的 5：%r" % (data["start_frame"],))
        self.assertEqual(data["requests"][0]["frame"], 5)
        self.assertEqual(data["requests"][1]["frame"], truth)
        self.assertEqual(data["live_end_frame"], truth, "末帧不是从键重算出来的：%r" % (data,))
        self.assertEqual(data["end_frame"], truth, "装载记录那一头变了（文件里是 620）：%r" % (data,))
        # 窗口**下界**也跟着文件走：第 4 帧要在点名里被拒绝
        proc2, _, _ = gui_dump("start-5-below", "--project-load", patched, "--timeline-scrub", "4")
        self.assertNotEqual(proc2.returncode, 0, "文件里 start=5，却擦得到第 4 帧：\n%s" % text_of(proc2))
        self.assertIn("5", text_of(proc2), "拒绝里没有点名下界 5：\n%s" % text_of(proc2))


class ProjectFormatTest(ProjectFixture):
    """票面 Checklist 2 与最后一条：版本比程序新时拒绝；缺必需字段一律拒绝（不许静默用默认值）。"""

    def test_a_newer_format_is_refused_with_the_version_named(self):
        """format 版本比程序新 ⇒ 拒绝，且点名两个版本号。"""
        patched = patch_json(self.basic, work("newer.project.json"),
                             lambda doc: doc.__setitem__("format", "mmdm.project/7"))
        proc, _, _ = gui_dump("newer", "--project-load", patched, "--timeline-scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "新版本的工程文件被读进来了：\n%s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("mmdm.project/7", text, "拒绝里没点名文件里的版本：%s" % text)
        self.assertIn("mmdm.project/1", text, "拒绝里没点名本程序认识的版本：%s" % text)
        self.assertIn("新", text, "拒绝里没说清新旧关系：%s" % text)
        # 认不出来的 format 也拒绝（不是「忽略这一格用默认值」）
        patched2 = patch_json(self.basic, work("alien.project.json"),
                              lambda doc: doc.__setitem__("format", "somethingelse/1"))
        proc2, _, _ = gui_dump("alien", "--project-load", patched2, "--timeline-scrub", "0")
        self.assertNotEqual(proc2.returncode, 0, "认不出的 format 被放过了：\n%s" % text_of(proc2))
        # 正控：同一份文件不改 format 就能读（说明上面两条不是「这台机器读不了工程文件」）
        proc3, data3, _ = gui_dump("format-control", "--project-load", self.basic, "--timeline-scrub", "0")
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertEqual(data3["project"]["load_format"], "mmdm.project/1")

    def test_missing_required_fields_are_refused_by_name(self):
        """反证：把**必需**字段删掉时读入必须报错，而不是静默用默认值。

        逐个删：format / ik_graph / scene.timeline.start / 模型的 motion 整块。
        """
        cases = []
        text = project_text(self.basic)
        cases.append(("no-format", '"format": "mmdm.project/1",\n', ""))
        cases.append(("no-ik-graph", '  "ik_graph": {\n', '  "ik_graph_missing": {\n'))
        cases.append(("no-start", '      "start": 0,\n', ""))
        cases.append(("no-motion", '        "motion": {\n', '        "motion_missing": {\n'))
        for name, needle, replacement in cases:
            self.assertIn(needle, text, "工程文件里没有 %r（格式变了？）" % needle)
            target = work(name + ".project.json")
            with open(target, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text.replace(needle, replacement, 1))
            proc, _, _ = gui_dump(name, "--project-load", target, "--timeline-scrub", "0")
            self.assertNotEqual(proc.returncode, 0,
                                "缺 %s 竟然读进来了（静默用默认值？）：\n%s" % (name, text_of(proc)))
            self.assertIn("project", text_of(proc), "拒绝里没有点名字段路径：\n%s" % text_of(proc))
        # 命中的那一格：一条骨键的 frame
        def drop_frame(doc):
            doc["scene"]["models"][0]["motion"]["bone_tracks"][3]["keys"][0].pop("frame")
        patched = patch_json(self.basic, work("no-frame.project.json"), drop_frame)
        proc, _, _ = gui_dump("no-frame", "--project-load", patched, "--timeline-scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "少一个 frame 竟然读进来了：\n%s" % text_of(proc))
        self.assertIn("frame", text_of(proc), "点名里没有说清缺的是 frame：\n%s" % text_of(proc))

    def test_conflicting_flags_are_refused(self):
        """--project-load 与「会话数据」那一组互斥（那些值都在文件里；两个来源必然漂）⇒ rc=2 点名。"""
        for flag, value in (("--model", self.model), ("--motion", self.source), ("--profile", "none"),
                            ("--start", "0"), ("--end", "10"), ("--substeps", "2"),
                            ("--camera-aspect", "1.6"), ("--no-frame-cache", None)):
            argv = ["--timeline-dump", work("conflict.json"), "--project-load", self.basic, "--timeline-scrub",
                    "0", flag]
            if value is not None:
                argv.append(value)
            proc = run_gui(*argv)
            self.assertEqual(proc.returncode, 2, "%s 与 --project-load 同时给竟然不是 rc=2：\n%s"
                             % (flag, text_of(proc)))
            self.assertIn(flag, text_of(proc), "拒绝里没点名 %s：\n%s" % (flag, text_of(proc)))

    def test_unknown_members_are_preserved_verbatim(self):
        """票面 Checklist 2：**未知字段原样保留**（读进来不认识的成员，写回去一个字节都不改）。

        独立生产者：Python 自己把一段**原文**插到根对象的末尾（写出去把未知成员附在末尾），
        然后 读 -> 写 的 sha256 必须与**插过的那份**逐字节相同。
        会失败的路：写出去丢掉未知成员（或把它们重新排版）⇒ sha 不同，当场红。
        """
        snippet = '  "t20_root_note": {"kept": [1, 2], "why": "unknown members are preserved verbatim"}'
        text = project_text(self.basic)
        tail = "  }\n}\n"
        self.assertTrue(text.endswith(tail), "工程文件的尾巴不是预期的形状：%r" % (text[-12:],))
        patched = work("unknown.project.json")
        with open(patched, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text[:-len(tail)] + "  },\n" + snippet + "\n}\n")
        again = work("unknown-again.project.json")
        proc, data, _ = gui_dump("unknown", "--project-load", patched, "--timeline-scrub", "0",
                                 "--project-save", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIn(snippet, project_text(again), "未知成员没有原样出现在写出去的文件里")
        self.assertEqual(sha256_of(patched), sha256_of(again),
                         "带未知成员的工程文件读回来再写出去不是逐字节相同：\n%s" % text_of(proc))
        self.assertEqual(data["project"]["preserved_unknown_members"], 1,
                         "保留的未知成员条数不对：%r" % (data["project"],))
        # 再来一轮（不动点）
        third = work("unknown-third.project.json")
        proc2, data2, _ = gui_dump("unknown-2", "--project-load", again, "--timeline-scrub", "0",
                                   "--project-save", third)
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(sha256_of(third), sha256_of(again), "第二轮不再是不动点")
        self.assertEqual(data2["project"]["preserved_unknown_members"], 1)

    def test_unknown_members_at_every_level_survive(self):
        """同一件事更深一层：root / scene / model / viewport / session / ik_graph 六处各插一个未知成员。

        判据：装载回来再写出去之后，六处的值**深相等**（Python 自己 json 读出来的），条数 = 6。
        （逐字节那一条在地板层钉住了：见上一个用例。）
        """
        def mutate(doc):
            doc["t20_root"] = {"a": [1, 2, 3]}
            doc["scene"]["t20_scene"] = "scene level"
            doc["scene"]["models"][0]["t20_model"] = {"kept": True}
            doc["viewport"]["t20_viewport"] = [0.5, 1.5]
            doc["session"]["t20_session"] = None
            doc["ik_graph"]["t20_graph"] = {"present": False, "why": "unknown"}

        patched = patch_json(self.basic, work("unknown-levels.project.json"), mutate)
        again = work("unknown-levels-again.project.json")
        proc, data, _ = gui_dump("unknown-levels", "--project-load", patched, "--timeline-scrub", "0",
                                 "--project-save", again)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(patched, encoding="utf-8") as handle:
            before = json.load(handle)
        with open(again, encoding="utf-8") as handle:
            after = json.load(handle)
        self.assertEqual(after["t20_root"], before["t20_root"])
        self.assertEqual(after["scene"]["t20_scene"], before["scene"]["t20_scene"])
        self.assertEqual(after["scene"]["models"][0]["t20_model"],
                         before["scene"]["models"][0]["t20_model"])
        self.assertEqual(after["viewport"]["t20_viewport"], before["viewport"]["t20_viewport"])
        self.assertEqual(after["session"]["t20_session"], before["session"]["t20_session"])
        self.assertEqual(after["ik_graph"]["t20_graph"], before["ik_graph"]["t20_graph"])
        self.assertEqual(data["project"]["preserved_unknown_members"], 6,
                         "六处未知成员，保留条数应当也是 6：%r" % (data["project"],))


class ProjectGraphTest(ProjectFixture):
    """ADR-0011 的补记：图**进**工程文件、当**不透明 blob**（版本在 format 里；读入不解析内容）。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.derived = work("derived.ikgraph")
        proc = run_cli("ik_graph_from_model", "--model", LEG_PMX, "--bindings", cls.derived)
        if proc.returncode != 0:
            raise AssertionError("独立生产者建不出图：\n%s" % text_of(proc))
        cls.with_graph = os.path.join(TMP, "graph.project.json")
        cls.graph_echo = os.path.join(TMP, "graph-echo.ikgraph")
        proc, data, _ = gui_dump("graph", "--model", LEG_PMX, "--motion", LEG_VMD, "--profile", "none",
                                 "--ik-graph", cls.derived, "--timeline-scrub", "0",
                                 "--project-save", cls.with_graph, "--project-write-graph", cls.graph_echo)
        if proc.returncode != 0 or data is None:
            raise AssertionError("带图的会话存不出工程文件：\n%s" % text_of(proc))
        cls.graph_dump = data

    def test_graph_blob_round_trips_byte_for_byte(self):
        """blob 逐字节往返：会话 -> 工程文件 -> 会话 的 .ikgraph 都等于独立生产者建的那一份。

        判据（Python 自己读盘）：
          * 会话交出来的两份 .ikgraph 与 derived 逐字节相同；
          * 工程文件里那格的字节（text 承载 ⇒ utf-8 编码；hex 承载 ⇒ fromhex）与 derived 逐字节相同，
            而且它自报的 bytes / sha256 与 Python 自己算的相同；
          * 存 -> 读 -> 再存 仍然逐字节相同（图那一格也在里面）。
        """
        self.assertEqual(read_bytes(self.graph_echo), read_bytes(self.derived),
                         "会话交出来的图不是派生图的原样字节")
        again = work("graph-again.project.json")
        echo2 = work("graph-echo-2.ikgraph")
        proc, data, _ = gui_dump("graph-load", "--project-load", self.with_graph, "--timeline-scrub", "0",
                                 "--project-save", again, "--project-write-graph", echo2)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(read_bytes(echo2), read_bytes(self.derived), "从工程文件装载回来的图变了")
        self.assertEqual(sha256_of(again), sha256_of(self.with_graph),
                         "带图的工程文件读回来再写出去不是逐字节相同：\n%s" % text_of(proc))
        doc = load_project(self.with_graph)
        blob = doc["ik_graph"]
        self.assertTrue(blob["present"], "%r" % (blob,))
        self.assertEqual(blob["format"], "mmdm.project.ikgraph/1", "%r" % (blob,))
        carrier = "text" if "text" in blob else "hex"
        payload = blob[carrier].encode("utf-8") if carrier == "text" else bytes.fromhex(blob[carrier])
        self.assertEqual(payload, read_bytes(self.derived), "工程文件里那格的字节与派生图不同")
        self.assertEqual(blob["sha256"], hashing.sha256_bytes(payload), "%r" % (blob,))
        self.assertEqual(blob["bytes"], len(payload), "%r" % (blob,))
        self.assertEqual(data["project"]["graph_bytes"], len(payload))
        self.assertEqual(data["project"]["graph_sha256"], hashing.sha256_bytes(payload))
        self.assertEqual(data["project"]["graph_carrier"], carrier)
        self.assertEqual(data["ik_graph_text_sha256"],
                         hashing.sha256_bytes(read_bytes(self.derived)))

    def test_a_graph_that_does_not_match_the_model_is_refused_by_name(self):
        """换错模型：把工程文件里的模型引用改成另一个 PMX（图不动）⇒ 装载**点名拒绝**。

        这是「读入不解析内容、用的时候才拒绝」的直接判据：读侧只搬运字节，唯一解析器 + 与模型对账
        发生在会话装载那一刻。会失败的路：兜底「对不上也装进去」⇒ 这里读到 rc=0，当场红。
        """
        def mutate(doc):
            doc["scene"]["models"][0]["reference"] = relative_reference(OTHER_PMX, self.with_graph)

        patched = patch_json(self.with_graph, work("wrong-model.project.json"), mutate)
        proc, _, _ = gui_dump("wrong-model", "--project-load", patched, "--timeline-scrub", "0")
        self.assertNotEqual(proc.returncode, 0, "模型对不上的图被装进来了：\n%s" % text_of(proc))
        text = text_of(proc)
        self.assertIn("约束图", text, "拒绝里没有点名约束图：%s" % text)
        self.assertIn("对不上", text, "拒绝里没有说清对不上模型这件事：%s" % text)
        self.assertIn("6", text, "拒绝里没有点名图是按 6 根骨建的：%s" % text)
        # 正控：同一份文件不改引用就能读（上面那条不是「这台机器读不了这张图」）
        proc2, data2, _ = gui_dump("graph-control", "--project-load", self.with_graph, "--timeline-scrub", "0")
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["ik_graph_constraints"], 1)
        # 另一半：内容坏掉（bytes / sha256 自洽地跟着改）⇒ 拒绝发生在**用**的时候，不是读的时候
        def corrupt(doc):
            payload = b"this is not an ikgraph\n"
            doc["ik_graph"]["text"] = payload.decode("utf-8")
            doc["ik_graph"]["bytes"] = len(payload)
            doc["ik_graph"]["sha256"] = hashing.sha256_bytes(payload)
            self.assertNotIn("text_hex", doc["ik_graph"], "这次改的是 text 承载")

        broken = patch_json(self.with_graph, work("broken-graph.project.json"), corrupt)
        proc3, _, _ = gui_dump("broken-graph", "--project-load", broken, "--timeline-scrub", "0")
        self.assertNotEqual(proc3.returncode, 0, "内容坏掉的图被装进来了：\n%s" % text_of(proc3))
        self.assertIn("约束图", text_of(proc3), "拒绝里没有点名约束图：%s" % text_of(proc3))


    def test_a_self_inconsistent_blob_is_refused_by_name(self):
        """自洽字段（bytes / sha256）**必须被判据看着**：改坏任意一个 ⇒ 读入点名拒绝。

        理由（tech lead 裁决）：一个没有被判据看着的自洽字段，就是一个「承诺得比它判的多」的字段。
        实测两处：只改 sha256 / 只改 bytes（另一处不动）都必须 rc=1 且点名那一格与「自相矛盾」；
        正控：同一份文件不改就读得进来。
        """
        def break_digest(doc):
            doc["ik_graph"]["sha256"] = "0" * 64

        def break_bytes(doc):
            doc["ik_graph"]["bytes"] = int(doc["ik_graph"]["bytes"]) + 1

        cases = (("blob-digest", break_digest, "sha256"), ("blob-bytes", break_bytes, "bytes"))
        for name, mutate, field in cases:
            patched = patch_json(self.with_graph, work(name + ".project.json"), mutate)
            proc, _, _ = gui_dump(name, "--project-load", patched, "--timeline-scrub", "0")
            self.assertNotEqual(proc.returncode, 0,
                                "自洽字段 %s 被改坏竟然读进来了：\n%s" % (field, text_of(proc)))
            self.assertIn("ik_graph." + field, text_of(proc),
                          "拒绝里没有点名 ik_graph.%s：\n%s" % (field, text_of(proc)))
            self.assertIn("自相矛盾", text_of(proc),
                          "拒绝里没有说清「自相矛盾」：\n%s" % text_of(proc))
        # 正控：同一份文件不改就读得进来（上面两条不是「这台机器读不了带图的文件」）
        proc, data, _ = gui_dump("blob-control", "--project-load", self.with_graph, "--timeline-scrub", "0")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(data["project"]["loaded"], "%r" % (data["project"],))


class ProjectExportSurfaceTest(ProjectFixture):
    """票面 Checklist 3：工程文件**不出现在导出面** —— 删掉它，交付的 PMX + VMD 依然完整。"""

    #: single-leg-ik.pmx 的根骨（不是 IK 链上的骨 ⇒ 写旋转键不会撞上票 37 的拒绝）
    BONE = "全ての親"

    def test_the_delivery_does_not_depend_on_the_project_file(self):
        """独立生产者 = CLI 的 motion_set_key（交付那份 VMD）。判据：

          * 源 PMX / VMD 的 sha256 在做完一堆工程文件操作之后**一个字节都没变**；
          * 同一份交付产物在**工程文件存在**与**删掉之后**两次跑出**相同**的 sha256（且 rc=0）。
        会失败的路：把工程文件当成交付的一环（CLI 需要它才能跑）⇒ 删掉那次红。
        """
        before = (sha256_of(LEG_PMX), sha256_of(LEG_VMD))
        project = os.path.join(TMP, "surface.project.json")
        proc, _, _ = gui_dump("surface", "--model", LEG_PMX, "--motion", LEG_VMD, "--profile", "none",
                              "--timeline-scrub", "0", "--project-save", project)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(os.path.isfile(project), "工程文件没落盘 ⇒ 这个用例的前提不成立")
        self.assertEqual((sha256_of(LEG_PMX), sha256_of(LEG_VMD)), before,
                         "工程文件的存读改动了源资产（PMX / VMD）—— 它们必须是只读的")
        out_with = work("delivery-with-project.vmd")
        proc_cli = run_cli("motion_set_key", "--model", LEG_PMX, "--motion", LEG_VMD, "--bone", self.BONE,
                           "--frame", "5", "--translation", "1,2,3", "--rotation", "0,0,0,1",
                           "--output", out_with)
        self.assertEqual(proc_cli.returncode, 0, text_of(proc_cli))
        # ★ 删掉工程文件 ★
        os.remove(project)
        self.assertFalse(os.path.isfile(project))
        out_without = work("delivery-without-project.vmd")
        proc_cli2 = run_cli("motion_set_key", "--model", LEG_PMX, "--motion", LEG_VMD, "--bone", self.BONE,
                            "--frame", "5", "--translation", "1,2,3", "--rotation", "0,0,0,1",
                            "--output", out_without)
        self.assertEqual(proc_cli2.returncode, 0,
                         "删掉工程文件之后交付路径跑不起来了：\n%s" % text_of(proc_cli2))
        self.assertEqual(sha256_of(out_with), sha256_of(out_without),
                         "交付的 VMD 与工程文件在不在有关（它不该出现在导出面上）")
        self.assertEqual((sha256_of(LEG_PMX), sha256_of(LEG_VMD)), before, "源资产变了")
        self.assertGreater(os.path.getsize(out_with), 0)
