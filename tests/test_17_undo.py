#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 17：撤销栈 —— 撤销只回退**编辑数据**、无头可用、且擦洗不进栈。

本文件钉票面的 7 条判据 + 3 条附判据（清单 build/t17exp/IMPL-17-checklist.md §3），
每条都带**会失败的路径**（判据注释里点名它；其中四条是**源码级反证**，原始输出在票面 §Comments）：

  1  撤销"**删键**"：edit_digest() 回到编辑前 **且** 产品字节 == **源文件字节**（Python 读盘算源）
      · 会失败的路 —— **逆算子**：同一场景改用 motion_set_key 把那条记录写回去 ⇒ 产品字节 ≠ 源
        （E1 实测：记录被摆到"同轨按帧号的前一条之后"，源里扁平记录号远大于撤销后恢复出来的槽位 —— 两个号都按政策移除）。
        本文件把这条**当反例跑**（同一份判据下的两个候选当场分开）。
  1b 撤销"删掉**末帧**的键"：max_frame / timeline.end **长回**装载值（入库样机：620 -> 615）
      · 会失败的路 —— 恢复若沿用"frame ≤ max_frame"那条界 ⇒ 恢复被点名拒绝 ⇒ 红。
  2  撤销"**插键**"（含**建轨**那一次）：edit_digest() 回到编辑前；控制组（轨已存在）也绿
      · 会失败的路 —— 只删键、把空轨留在 bone_tracks 里（E2 实测 47b0dbfd… ≠ 826ccd21…）。
        本文件同样把"逆算子"当反例跑，并当场演示**控制组相等 / 新建轨不等**（那条判据的区分力）。
  3  撤销"**替换**"：产品字节 == 源 + 该记录原样（含非规范的插值原字节）
      · 会失败的路 —— 只恢复值、不恢复整条记录（记录会被摆到帧邻居槽位）⇒ 产品字节 ≠ 源。
  4  **恢复也走算子**：撤销之后"编辑数据变了 ⇒ 算子成功跑过"仍成立
      · 会失败的路 —— $MMDM_RESTORE_BYPASS=direct-write（让恢复直接写 Scene）⇒ 必须红。
  5  撤销后 **ADR-0009**：撤销后帧 N 的 pose_sha256 == **另一个进程**装载源文件跑到 N 的字节，
     且撤销前那一帧确实不同（判据非空）
      · 会失败的路 —— 撤销后不作废世界（world_frame_ 不置 −1）⇒ 交回**撤销前**姿态 ⇒ 红。
  6  **擦洗四段**：编辑（depth=1、cursor=1、栈顶 S0）→ 擦 100 → 回擦 5 → 擦 100
      → 断言 depth / cursor / 栈顶字节 / record_calls 四段都不变，且那条编辑**仍然可撤销**
      · 三条会失败的路（源码级）：① 擦洗里 push_undo ② 推一条 changed=false 记录 ③ 只动游标。
  7  **事务边界**：一次手势 = 一次事务 = 恰好一次缝调用（grab 整跑 edit.attempted 恰好 1 次）
      · 会失败的路 —— 在 move() 里也写回 ⇒ 计数 2 ⇒ 红；undo/redo 自身压栈 ⇒ depth/栈顶红。
  附① 产品字节的编码/写盘那一步不动栈（record_calls 恰好等于编辑次数、dangling 恒 0）
      · 会失败的路 —— 编码路径顺手 record() 一条 ⇒ 计数/dangling 红。
      ★ 登记：今天**没有**"存盘动作"这个对象（工程文件是票 20）⇒ "save 不清栈"那一半无靶；
      这一条测的是**它的近邻**（编码/写盘那一步），票面 §Comments 里如实登记。
  附② **load = 新会话 ⇒ 空栈 / 进程结束即丢弃**：另一个进程的第一条 op 是 undo ⇒ 点名"没有可撤销的"
      且 depth=0；正控 = $MMDM_TIMELINE_SHRINK_LAST_FRAME（**装载期**的编辑**会**进栈 ⇒ depth≥1）
      · 会失败的路 —— 栈被持久化（跨会话）⇒ 那个 undo 会成功 ⇒ 红。
  附③ **适用域**：载体不可复现（cam-authored.vmd）时，"逐位回到过去"**只在会话内**成立 ——
      用例**点名**这条，不许静默（会话摘要回来，但产品字节**不可能**等于源文件）。

另：编辑状态摘要的覆盖面（票 17 提交 1，docs §21）也在这里钉一条：
  * Scene::camera_keyframes 进摘要（按字节改一处相机键 ⇒ 摘要必须变；改回去 ⇒ 逐位回来）；
  * 图那一格是**点名的** graph=absent（不是空字节）；
  * 票 15 那一行字面值**重记一次**（旧值在注释里，新值钉在用例里）。

跳过与红的分界：
  * 模型 = require_miku()：缺 ⇒ **红**（第三类资产，没有 skip 这条路）；
  * 源动作 = **入库样机** assets/fixtures/shrinkable-tail.vmd（票 55b 生成、随仓库走）⇒ 缺了是**红**，
    不是 skip。它为什么够用：末帧 620 上**只有两条骨键**（センター / 頭，都是 miku 的原名）、IK 关关键在
    610（**不在末帧**）、一条形态键在 615 ⇒ 删掉末帧那两条之后活范围真的从 620 缩到 615；
  * ★ 票 52 ★ collect2/cam-authored.vmd 改读**库内** assets/mmd-authored/cam-authored.vmd（票 48 入库）
    ⇒ 库内文件缺了是**红**（不是 skip）：它随仓库走，没有「本机没采过」这回事。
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

TMP = os.path.join(ROOT, "build", "test-tmp", "t17-undo")
CLI = os.path.join(ROOT, "build", "mmdm.exe")
DUMP_SCHEMA = "mmdm_gui.gizmo.dump/1"
TIMELINE_SCHEMA = "mmdm_gui.timeline.dump/1"
# ★ 票 55b ★：源动作改读**入库样机**（原来读 .dsh/ground/ 下的第三方动作）。
SHIPPED_SOURCE = os.path.join(ROOT, "assets", "fixtures", "shrinkable-tail.vmd")
# ★ 票 52：改读**库内**（assets/mmd-authored/）★ 判据的常量一个都没改：附③那几个数
#   （源 416 字节、重编码 379 字节、首差 byte 367）与"产品字节不可能等于源文件"这条适用域照旧。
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


PENDULUM_PMX = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.pmx")
PENDULUM_VMD = os.path.join(ROOT, "assets", "fixtures", "single-joint-pendulum.vmd")

# 票 15 记录的那一行字面值（**重记一次**：旧值 + 新值 + 由票 17 提交 1 取代；理由见 docs §21.2）。
#   旧 e6cd32869ef98c4fc8af132e20a25325c6c699ad47302ab20646669d07776dd0  （mmdm.edit-digest/1，
#      不覆盖 Scene::camera_keyframes、也没有会话持有的图那一格）
#   新 fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4  （digest/2 + 场景相机轨 +
#      点名的 graph=absent 那一格）
PENDULUM_EDIT_DIGEST_AFTER_TICKET_17 = \
    "fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4"

# 会改变本票判定的环境变量：每个用例都**显式清掉**（不显式清环境时"本机绿"证明不了什么）。
INJECTIONS = ("MMDM_EDIT_BYPASS", "MMDM_RESTORE_BYPASS", "MMDM_TIMELINE_WRITE_EDIT",
              "MMDM_TIMELINE_SHRINK_LAST_FRAME", "MMDM_TIMELINE_CACHE_CORRUPT",
              "MMDM_TIMELINE_TIME_BASE", "MMDM_PICK_IGNORE_BOUNDS", "MMDM_PICK_NEAREST_BONE",
              "MMDM_GIZMO_FLIP_AXIS", "MMDM_GIZMO_IGNORE_CONSTRAINT", "MMDM_GIZMO_WIDGET_CORRUPT")


# ---------------------------------------------------------------- 驱动（与票 13/15/16/33 同一份定位）

def run_gui(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 1800)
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


def run_cli(*argv, **kwargs):
    timeout = kwargs.pop("timeout", 1800)
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    if not os.path.isfile(CLI):
        raise unittest.SkipTest("缺 %s；补：cmd //c \"tools\\build.bat\"" % CLI)
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT, env=env)


def write_json(path, payload):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)


def read_json(path):
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashing.sha256_bytes(handle.read())


def gizmo_dump(name, ops, model=None, motion=None, extra=(), env=None, frame=None):
    """跑一次 --gizmo-dump，返回 (proc, 解析好的 JSON 或 None)。模型/动作由参数给（没有默认）。"""
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    argv = ["--gizmo-dump", path, "--model", model, "--profile", "none"]
    if motion:
        argv += ["--motion", motion]
    if frame is not None:
        argv += ["--frame", str(frame)]
    for op in ops:
        argv += ["--gizmo-op", op]
    argv += list(extra)
    proc = run_gui(*argv, env=env)
    return proc, read_json(path)


def timeline_dump(name, model, motion, *extra, env=None):
    path = os.path.join(TMP, name + ".json")
    if os.path.exists(path):
        os.remove(path)
    proc = run_gui("--timeline-dump", path, "--model", model, "--motion", motion, *extra, env=env)
    return proc, read_json(path)


def setkey_op(bone, frame, translation, rotation):
    return "setkey:%s:%d:%s:%s" % (bone, frame, translation, rotation)


def delkey_op(bone, frame):
    return "delkey:%s:%d" % (bone, frame)


def op_of(data, index):
    return data["results"][index]


def seam_calls(data):
    """整跑里"缝被真的调用过"的次数（= 走完且判得 ok 的编辑请求数）。"""
    return sum(1 for result in data["results"]
               if result.get("edit") and result["edit"]["attempted"])


# ---------------------------------------------------------------- 独立的 VMD 解析（期望值不由实现造）

def decode_name(raw):
    for encoding in ("cp932", "shift_jis", "utf-8"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def read_vmd(path):
    """VMD 0002 的骨/形态/相机三段（本文件自己一份）。

    骨记录：15 名字 + 4 帧号 + 12 平移 + 16 旋转 + 64 插值。**file_record 就是它在骨段里的下标**
    （票 25 的扁平槽位），所以本解析器同时是"槽位"这个期望值的独立生产者。
    """
    with open(path, "rb") as handle:
        data = handle.read()
    if data[:25] != b"Vocaloid Motion Data 0002":
        raise AssertionError("这份动作不是 VMD 0002：%s" % path)
    offset = 50
    bone_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    bones = []
    for index in range(bone_count):
        name = decode_name(data[offset:offset + 15].split(b"\x00")[0])
        frame = struct.unpack_from("<I", data, offset + 15)[0]
        translation = struct.unpack_from("<3f", data, offset + 19)
        rotation = struct.unpack_from("<4f", data, offset + 31)
        bones.append({"bone": name, "frame": frame, "translation": translation, "rotation": rotation,
                      "file_record": index})
        offset += 111
    morph_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    morphs = [{"frame": struct.unpack_from("<I", data, offset + 23 * i + 15)[0], "file_record": i}
              for i in range(morph_count)]
    offset += 23 * morph_count
    camera_count = struct.unpack_from("<I", data, offset)[0]
    offset += 4
    camera_offset = offset
    cameras = [{"frame": struct.unpack_from("<I", data, offset + 61 * i)[0],
                "record_offset": offset + 61 * i} for i in range(camera_count)]
    return {"bytes": data, "bones": bones, "morphs": morphs, "cameras": cameras,
            "camera_offset": camera_offset}


def tracks_of(parsed):
    tracks = {}
    for key in parsed["bones"]:
        tracks.setdefault(key["bone"], []).append(key)
    return tracks


def max_frame_of(parsed):
    frames = [key["frame"] for key in parsed["bones"]] + [key["frame"] for key in parsed["morphs"]]
    frames += [key["frame"] for key in parsed["cameras"]]
    return max(frames) if frames else 0


def float_text(value):
    return "%.9g" % value


def translation_of(key):
    return ",".join(float_text(value) for value in key["translation"])


def rotation_of(key):
    return ",".join(float_text(value) for value in key["rotation"])


def neighbour_slot(parsed, bone, frame):
    """逆算子（motion_set_key）会把这条记录摆到哪：同轨"按帧号的前一条"之后；没有前一条 ⇒ 整段末尾。

    这就是 E1 的坏法（`draft_order_for_insert`：继承前一条的 order ⇒ stable_sort 后紧跟它）。
    """
    keys = tracks_of(parsed)[bone]
    lower = [key["file_record"] for key in keys if key["frame"] < frame]
    return (max(lower) + 1) if lower else len(parsed["bones"])


def pick_delete_target(parsed, minimum_gap=50):
    """挑一条"源槽位离帧邻居槽位很远"的记录 —— 判据 1/3 要能区分两个候选的那一条。

    返回 (bone, frame, flat, slot, gap)，按 gap 从大到小；找不到 ⇒ 断言失败（不许静默换判据）。
    """
    candidates = []
    for bone, keys in tracks_of(parsed).items():
        for key in keys:
            if key["frame"] == 0:
                continue
            slot = neighbour_slot(parsed, bone, key["frame"])
            gap = abs(key["file_record"] - slot)
            if gap >= minimum_gap:
                candidates.append((gap, key["file_record"], bone, key["frame"], slot))
    if not candidates:
        raise AssertionError("这份动作里没有'源槽位与帧邻居槽位差 >= %d'的记录：判据 1 没有分辨力"
                             % minimum_gap)
    candidates.sort(reverse=True)
    gap, flat, bone, frame, slot = candidates[0]
    return bone, frame, flat, slot, gap


def canonical_interpolation_block(block):
    """VMD 骨键 64 字节插值块的**规范**重建（布局同 io/vmd_file.cpp 的 canonical_bone_interpolation_block）。

    它是"这条记录的原字节**能不能**从 4 条曲线规范重建"这个问题的独立判据：
    两者不等 ⇒ 读侧会把那 64 字节原样带在载荷里（票 25）⇒ 撤销必须把它们原样放回去。
    """
    # 通道 ch 占第 ch 个 16 字节行，行内序 (x1, y1, x2, y2) = {0, 4, 8, 12}
    #（io/vmd_file.cpp 的 read_bone_interpolation 与它是同一条布局）。
    curve = [(block[16 * ch], block[16 * ch + 4], block[16 * ch + 8], block[16 * ch + 12])
             for ch in range(4)]
    xx1, yx1, zx1, rx1 = curve[0][0], curve[1][0], curve[2][0], curve[3][0]
    xy1, yy1, zy1, ry1 = curve[0][1], curve[1][1], curve[2][1], curve[3][1]
    xx2, yx2, zx2, rx2 = curve[0][2], curve[1][2], curve[2][2], curve[3][2]
    xy2, yy2, zy2, ry2 = curve[0][3], curve[1][3], curve[2][3], curve[3][3]
    rows = [
        [xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
        [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
        [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
        [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0],
    ]
    return bytes(value for row in rows for value in row)


def raw_block_of(parsed, key):
    record_offset = 54 + key["file_record"] * 111
    return parsed["bytes"][record_offset + 47:record_offset + 111]


def raw_is_non_canonical(parsed, key):
    block = raw_block_of(parsed, key)
    return block != canonical_interpolation_block(block)


def pick_non_canonical_key(parsed, model_bones, minimum_gap=50):
    """挑一条"原字节装不进规范重建"的源记录（用来钉载荷带的是**原样字节**）。

    要求它同时是判据 1/3 的目标（源槽位离帧邻居槽位很远），因为"只恢复值"的坏法也要在这一条上被抓住。
    """
    for key in parsed["bones"]:
        if key["bone"] not in model_bones:
            continue
        slot = neighbour_slot(parsed, key["bone"], key["frame"])
        if abs(key["file_record"] - slot) < minimum_gap:
            continue
        if raw_is_non_canonical(parsed, key):
            return key
    raise AssertionError("这份动作里没有'原字节装不进规范重建、且源槽位离帧邻居很远'的记录："
                         "载荷带原字节那一半没有靶")


def inspect_bones(model_path):
    """骨骼名清单的**独立生产者**：mmdm inspect 的 bone[...] 行（loader 自己说的名字）。"""
    proc = run_cli("inspect", "--model", model_path)
    names = []
    for line in text_of(proc).splitlines():
        if not line.startswith("[INFO] bone["):
            continue
        head, _, tail = line.partition("] '")
        name, _, rest = tail.partition("' parent=")
        names.append((name, rest))
    if not names:
        raise AssertionError("mmdm inspect 没有列出骨骼：" + text_of(proc))
    return names


def pick_insert_bone(parsed, inspected):
    """源动作里**没有轨**的一根骨（判据 2 的"建轨"那一半）。

    避开形态骨/IK 靶：优先那些名字里没有 'IK'/'ＩＫ'、且不是源动作里任何轨的骨。
    """
    existing = set(tracks_of(parsed))
    preferred = []
    for name, rest in inspected:
        if name in existing:
            continue
        if "IK" in name.upper() or "ＩＫ" in name:
            continue
        if name.startswith(("右足", "左足", "右つま先", "左つま先")):
            continue
        preferred.append(name)
    if not preferred:
        raise AssertionError("找不到源里没有轨的骨：判据 2 没有靶")
    # 设计轮实测用过 右胸１（源里没有它的轨）⇒ 优先它，其余按 inspect 的顺序。
    for special in ("右胸１", "左胸１", "上半身2", "首"):
        if special in preferred:
            return special
    return preferred[0]


def first_source_keyframe(parsed, bone):
    keys = sorted(tracks_of(parsed)[bone], key=lambda key: key["frame"])
    return keys[0]


# ---------------------------------------------------------------- 夹具

class UndoCase(unittest.TestCase):
    """公共夹具：miku.pmx + 入库样机 shrinkable-tail.vmd（与票 33/36 同一份动作）。"""

    @classmethod
    def setUpClass(cls):
        os.makedirs(TMP, exist_ok=True)
        cls.model = require_miku()
        cls.source = SHIPPED_SOURCE
        cls.parsed = read_vmd(cls.source)
        cls.bones = tracks_of(cls.parsed)
        cls.max_frame = max(key["frame"] for key in cls.parsed["bones"])
        cls.source_sha256 = file_sha256(cls.source)
        cls.last_key = next(key for key in cls.parsed["bones"]
                            if key["frame"] == cls.max_frame and key["bone"] == "センター")
        cls.delete_bone, cls.delete_frame, cls.delete_flat, cls.delete_slot, cls.delete_gap =             pick_delete_target(cls.parsed)
        cls.bone_lines = inspect_bones(cls.model)
        cls.insert_bone = pick_insert_bone(cls.parsed, cls.bone_lines)
        inspected_names = set(name for name, _rest in cls.bone_lines)
        cls.replace_key = pick_non_canonical_key(cls.parsed, inspected_names)
        cls.replace_frame = cls.replace_key["frame"]

    def undo_run(self, name, ops, **kwargs):
        motion = kwargs.pop("motion", self.source)
        proc, data = gizmo_dump(name, ops, model=self.model, motion=motion, **kwargs)
        self.assertIsNotNone(data, "没有落到 JSON：%s" % text_of(proc))
        if os.environ.get("MMDM_RAW_OUTPUT") == "1":
            print("### %s\n$ %s\n%s" % (name, proc.args, text_of(proc)[:4000]))
        return proc, data

    def assert_at_load_digest(self, data, message):
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"], message)


# ---------------------------------------------------------------- 判据 1 / 1b / 2 / 3

class UndoRestoresTheRecordedBytesTest(UndoCase):
    """判据 1：撤销只回退**编辑数据**，产品字节逐位回到源文件；而求值结果由重算得到（判据 5 另测）。"""

    def test_1_undo_of_a_deleted_key_gives_the_source_bytes_and_the_load_digest_back(self):
        """撤销"删键"：edit_digest() 回到编辑前 **且** 产品字节 == 源文件字节（Python 读盘算的）。"""
        bone, frame, flat, slot, gap = (self.delete_bone, self.delete_frame, self.delete_flat,
                                        self.delete_slot, self.delete_gap)
        proc, data = self.undo_run("c1-delete-undo", [delkey_op(bone, frame), "undo"])
        delete, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        self.assertTrue(delete["ok"], "删键那一步没成：%r" % (delete["error"],))
        # 判据非空：编辑**真的**改了编辑数据（否则"回到编辑前"是白说的）。
        self.assertNotEqual(delete["edit"]["before_sha256"], delete["edit"]["after_sha256"],
                            "编辑没有改变编辑数据 ⇒ 这条判据是空的")
        self.assertTrue(undo["ok"], "撤销没成：%r" % (undo["error"],))
        self.assertEqual(undo["undo_top_before"], delete["undo_top"],
                         "撤销取的不是**那一条**事务的栈顶")
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "撤销之后 edit_digest() 没有逐位回到编辑前（%s != %s）"
                         % (undo["undo_digest_after"], data["edit_before_sha256"]))
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                         "整跑结束时编辑数据没有回到装载那一刻")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256,
                         "撤销之后的产品字节 != 源文件字节（%s != %s）"
                         % (undo["undo_product_sha256"], self.source_sha256))
        self.assertEqual(undo["undo_depth"], 1, "撤销把栈的层数动了")
        self.assertEqual(undo["undo_cursor"], 0, "撤销之后游标不是 0")
        self.assertEqual(undo["undo_top"], "", "撤销之后栈顶应当为空（没有可撤销的条目）")
        self.assertEqual(undo["undo_record_calls"], delete["undo_record_calls"],
                         "撤销自己去压栈了（record 被多叫了一次）")
        print("[t17] 判据1 载体 %s@%d：源里扁平 %d / 帧邻居槽位 %d（差 %d）；撤销后产品 == 源 %s"
              % (bone, frame, flat, slot, gap, self.source_sha256[:16]))

    def test_1_counterexample_the_inverse_operator_does_not_give_the_source_bytes_back(self):
        """会失败的路（E1 实测）：**逆算子**（motion_set_key 把同一条记录写回去）不是逐位回到过去。

        它写回去的**数**与源一样，但记录没有槽位（file_record = -1）⇒ 被摆到"同轨按帧号的前一条
        之后"（本机实测：源里扁平 %d → 帧邻居槽位 %d）。这条反例把判据 1 的两个候选**当场分开**。
        """
        bone, frame = self.delete_bone, self.delete_frame
        key = next(item for item in tracks_of(self.parsed)[bone] if item["frame"] == frame)
        proc, data = self.undo_run("c1-inverse", [delkey_op(bone, frame),
                                                  setkey_op(bone, frame, translation_of(key),
                                                             rotation_of(key))])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        restored = op_of(data, 1)
        self.assertTrue(restored["ok"], "%r" % (restored["error"],))
        self.assertNotEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                            "逆算子居然逐位回到了编辑前 ⇒ 判据 1 区分不开两个候选（那就没有牙）")
        self.assertNotEqual(restored["edit"]["product_sha256"], self.source_sha256,
                            "逆算子的产品字节等于源文件 ⇒ 判据 1 区分不开两个候选")
        print("[t17] 判据1 反例（逆算子）：源里扁平 %d，逆算子把它摆到帧邻居槽位 %d ⇒ 摘要 %s != %s"
              % (self.delete_flat, self.delete_slot, data["edit_after_sha256"][:16],
                 data["edit_before_sha256"][:16]))

    def test_1b_undo_of_the_last_frame_key_grows_the_range_back(self):
        """撤销"删掉**末帧**的键"：max_frame / timeline.end **长回**装载值（本机 %d）。

        末帧上不止一条记录（本机 620 上有 2 条：センター / 頭）⇒ 删掉这一帧上的**每一条**，范围才会变小；
        每一步都是一次手势（一步撤销），所以撤销要按次数走完。

        会失败的路：恢复沿用"frame <= max_frame"那条界 ⇒ 恢复被点名拒绝 ⇒ 红。
        另：这一条同时**独立复核**载荷带的是源记录的原字节（栈顶里的 raw_interp sha256
        必须 == Python 从盘上那 64 字节算出来的 sha256）。
        """
        frame = self.max_frame
        inspected = set(name for name, _rest in self.bone_lines)
        keys = [key for key in self.parsed["bones"]
                if key["frame"] == frame and key["bone"] in inspected]
        self.assertTrue(keys, "末帧 %d 上没有一条记录落在模型里：判据 1b 没有靶" % frame)
        target = min(keys, key=lambda key: key["file_record"])
        raw_block = raw_block_of(self.parsed, target)
        raw_sha256 = hashing.sha256_bytes(raw_block)
        # 前提（会红，不是静默）：这一条的原字节**装不进**规范重建 ⇒ 载荷必须原样带着它。
        self.assertTrue(raw_is_non_canonical(self.parsed, target),
                        "末帧这条记录的原字节能规范重建 ⇒ 载荷带原字节那一半在这一条上没有靶")
        ops = [delkey_op(key["bone"], frame) for key in keys]
        proc, data = self.undo_run("c1b-lastframe", ops + ["undo"] * len(ops))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        delete = op_of(data, 0)
        last_delete = op_of(data, len(keys) - 1)
        self.assertTrue(delete["ok"], "%r" % (delete["error"],))
        self.assertTrue(last_delete["ok"], "%r" % (last_delete["error"],))
        # 末帧上每一条都删掉之后，范围才会变小（只删其中一条时 620 还在）。
        self.assertLess(last_delete["max_frame_after"], frame, "删掉末帧的键之后会话没有把范围重算小")
        self.assertLess(last_delete["timeline_end_after"], frame, "时间轴末帧没有跟着重算小")
        # ★ 载荷带的必须是**源记录自己的**那 64 字节（不是重编码出来的近似）★
        self.assertIn("raw_interp={len=64,sha256=%s}" % raw_sha256, delete["undo_top"],
                      "栈顶的载荷里没有源记录的原字节（Python 从盘上算出来的 sha256 = %s）：%s"
                      % (raw_sha256, delete["undo_top"][-600:]))
        # 一次撤销就把范围长回去了（恢复**不**受 frame <= max_frame 那条界约束）。
        first_undo = op_of(data, len(ops))
        self.assertTrue(first_undo["ok"],
                        "撤销没成（frame <= max_frame 那条界回来了？）：%r" % (first_undo["error"],))
        self.assertEqual(first_undo["max_frame_after"], frame, "max_frame 没有长回装载值")
        self.assertEqual(first_undo["timeline_end_after"], frame, "timeline.end 没有长回装载值")
        self.assertEqual(first_undo["timeline_end_after"], data["end"], "活范围与装载记录不一致")
        # 全部撤销之后：摘要与产品字节都回到装载那一刻。
        last_undo = op_of(data, -1)
        self.assertTrue(last_undo["ok"], "%r" % (last_undo["error"],))
        self.assertEqual(last_undo["undo_digest_after"], data["edit_before_sha256"], "摘要没有回到编辑前")
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"])
        self.assertEqual(last_undo["undo_product_sha256"], self.source_sha256, "产品字节不等于源文件")
        self.assertEqual(last_undo["undo_depth"], len(ops), "层数不对")
        self.assertEqual(last_undo["undo_cursor"], 0)
        print("[t17] 判据1b 末帧 %d（%d 条记录）：删后 max_frame %d -> 一次撤销后 %d；源记录原字节 sha256 %s"
              % (frame, len(keys), last_delete["max_frame_after"], first_undo["max_frame_after"],
                 raw_sha256[:16]))

    def test_2_undo_of_an_insert_drops_the_track_it_created(self):
        """撤销"插键"：**含建轨那一次**（E2 的洞）—— 摘要回到编辑前，且载荷里 track_created=1。"""
        ops = [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c2-insert-new-track", ops)
        insert, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(insert["ok"], "%r" % (insert["error"],))
        self.assertIn("track_created=1", insert["undo_top"],
                      "这次插入建了一条新轨，可载荷里 track_created 不是 1：\n%s" % insert["undo_top"])
        self.assertTrue(undo["ok"], "撤销没成：%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "撤销之后摘要没回来（空轨留在 bone_tracks 里？）")
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"])
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256, "产品字节不等于源文件")
        print("[t17] 判据2 新建轨 %s@40：撤销后摘要 %s == 装载值" % (self.insert_bone, undo["undo_digest_after"][:16]))

    def test_2_control_group_insert_into_an_existing_track(self):
        """控制组：轨已存在时插键 → 撤销（载荷里 track_created=0）—— 同一条判据也必须绿。"""
        bone = self.delete_bone
        occupied = set(key["frame"] for key in tracks_of(self.parsed)[bone])
        frame = next(candidate for candidate in range(1, self.max_frame + 1) if candidate not in occupied)
        ops = [setkey_op(bone, frame, "1,2,3", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c2-insert-existing-track", ops)
        insert, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(insert["ok"], "%r" % (insert["error"],))
        self.assertIn("track_created=0", insert["undo_top"], insert["undo_top"])
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "控制组没有回到编辑前（判据在这里失焦了）")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256)
        print("[t17] 判据2 控制组 %s@%d（轨已存在）：撤销后摘要回到装载值" % (bone, frame))

    def test_2_counterexample_only_deleting_the_key_leaves_the_empty_track_behind(self):
        """会失败的路（E2 实测）：撤销"插键"只走 motion_delete_key ⇒ 建出来的空轨留在 bone_tracks 里。

        而且同一条判据在**控制组**（轨已存在）上相等 ⇒ 这条判据有分辨力（不是"什么都红"）。
        """
        proc, data = self.undo_run(
            "c2-inverse-new-track",
            [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"), delkey_op(self.insert_bone, 40)])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotEqual(data["edit_after_sha256"], data["edit_before_sha256"],
                            "只删键居然把新轨的事也抹掉了 ⇒ 载荷里的 track_created 没有意义")
        bone = self.delete_bone
        occupied = set(key["frame"] for key in tracks_of(self.parsed)[bone])
        frame = next(candidate for candidate in range(1, self.max_frame + 1) if candidate not in occupied)
        proc2, data2 = self.undo_run("c2-inverse-existing-track",
                                     [setkey_op(bone, frame, "1,2,3", "0,0,0,1"), delkey_op(bone, frame)])
        self.assertEqual(proc2.returncode, 0, text_of(proc2))
        self.assertEqual(data2["edit_after_sha256"], data2["edit_before_sha256"],
                         "控制组（轨已存在）也没回来 ⇒ 这条反例判的不是 track_created")
        print("[t17] 判据2 反例：新建轨 摘要 %s != %s（空轨留下）；控制组 %s == 装载值"
              % (data["edit_after_sha256"][:16], data["edit_before_sha256"][:16],
                 data2["edit_after_sha256"][:16]))

    def test_3_undo_of_a_replace_restores_the_whole_record(self):
        """撤销"替换"：产品字节 == 源 + 该记录**原样**（含非规范的原字节 —— 与栈顶的 sha256 对账）。"""
        bone, frame = self.replace_key["bone"], self.replace_key["frame"]
        raw_block = raw_block_of(self.parsed, self.replace_key)
        raw_sha256 = hashing.sha256_bytes(raw_block)
        self.assertTrue(raw_is_non_canonical(self.parsed, self.replace_key),
                        "挑的这条记录能规范重建 ⇒ 载荷带原字节那一半没有靶")
        ops = [setkey_op(bone, frame, "9,-9,9", "0,0,0,1"), "undo"]
        proc, data = self.undo_run("c3-replace-undo", ops)
        replace, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(replace["ok"], "%r" % (replace["error"],))
        self.assertNotEqual(replace["edit"]["before_sha256"], replace["edit"]["after_sha256"], "判据非空")
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "摘要没回到编辑前")
        self.assertEqual(undo["undo_product_sha256"], self.source_sha256,
                         "撤销之后产品字节 != 源文件字节（只恢复了值、没恢复整条记录？）")
        self.assertIn("file_record=%d" % self.replace_key["file_record"], replace["undo_top"],
                      "载荷里没有这条记录的源槽位：\n%s" % replace["undo_top"])
        self.assertIn("raw_interp={len=64,sha256=%s}" % raw_sha256, replace["undo_top"],
                      "载荷里没有这条记录的原字节（Python 算出来 %s）" % raw_sha256)
        print("[t17] 判据3 %s@%d：撤销后产品 == 源 %s；记录原字节 sha256 %s"
              % (bone, frame, self.source_sha256[:16], raw_sha256[:16]))

    def test_4_restoring_goes_through_the_operator_too(self):
        """判据 4：**恢复也走算子** —— "编辑数据变了 ⇒ 算子成功跑过"这条守卫对撤销同样成立。

        会失败的路：$MMDM_RESTORE_BYPASS=direct-write（让恢复直接写 Scene）⇒ 必须红。
        """
        proc, data = self.undo_run("c4-clean", [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"), "undo"])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(op_of(data, 1)["ok"], "%r" % (op_of(data, 1)["error"],))
        proc2, data2 = self.undo_run("c4-bypass", [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"), "undo"],
                                     env={"MMDM_RESTORE_BYPASS": "direct-write"})
        self.assertEqual(proc2.returncode, 1, "绕过算子直接恢复居然 rc=0：%s" % text_of(proc2))
        self.assertIsNotNone(data2)
        failing = op_of(data2, 1)
        self.assertFalse(failing["ok"], "注入之后撤销还是绿的：%r" % (failing,))
        self.assertIn("绕过了唯一的写回缝", failing["error"], failing["error"])
        self.assertIn("motion_restore_record", failing["error"], failing["error"])
        self.assertIn("编辑数据变了", failing["error"], failing["error"])
        print("[t17] 判据4 注入 $MMDM_RESTORE_BYPASS=direct-write ⇒ rc=1 + 点名：%s"
              % failing["error"][:120])

    def test_5_adr_0009_holds_after_undo_the_world_is_rebuilt(self):
        """判据 5：撤销之后帧 N 的姿态 == **另一个进程**装载源文件跑到 N 的姿态；撤销前确实不同。

        会失败的路：撤销之后不作废世界（world_frame_ 不置 −1）⇒ 交回**撤销前**那份结果。
        """
        bone, frame = self.replace_key["bone"], self.replace_key["frame"]
        key = self.replace_key
        proc_ref, ref = timeline_dump("c5-reference", self.model, self.source,
                                      "--profile", "none", "--timeline-scrub", str(frame))
        self.assertEqual(proc_ref.returncode, 0, text_of(proc_ref))
        reference_pose = ref["requests"][0]["frames"]["pose_sha256"]
        proc, data = self.undo_run("c5-edit-undo", [setkey_op(bone, frame, "9,-9,9", "0,0,0,1"), "undo"])
        edit, undo = op_of(data, 0), op_of(data, 1)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["frame"], frame, "撤销的可见性证据不在被编辑的那一帧上")
        self.assertEqual(undo["bone_name"], bone)
        self.assertNotEqual(edit["pose_after_sha256"], reference_pose,
                            "编辑之后那一帧的姿态与源一样 ⇒ 这条判据是空的")
        self.assertEqual(undo["pose_after_sha256"], reference_pose,
                         "撤销之后那一帧的姿态 != 另一个进程装载源文件跑到同一帧的姿态"
                         "（世界没有从起始帧重新跑到这一帧？）")
        self.assertTrue(undo["pose_changed"], "撤销前后那一帧的姿态没有变 ⇒ 可见性证据是空的")
        print("[t17] 判据5 %s@%d：源 %s / 编辑后 %s / 撤销后 %s"
              % (bone, frame, reference_pose[:16], edit["pose_after_sha256"][:16],
                 undo["pose_after_sha256"][:16]))


# ---------------------------------------------------------------- 判据 6：擦洗不进栈

class ScrubDoesNotTouchTheStackTest(UndoCase):
    """票面第 5 条的**直接**判据（票 15 只能给间接证据：摘要不变）。

    "擦洗推了一条空记录、或者把游标动了，摘要照样不变" —— 所以这里直接读栈的四段。
    """

    def test_6_scrub_four_segments(self):
        """编辑 → 擦 100 → 回擦 5 → 擦 100：四段里 depth / cursor / 栈顶字节 / record_calls 都不变。"""
        ops = [setkey_op(self.insert_bone, 40, "1,2,3", "0,0,0,1"),
               "scrub:100", "scrub:5", "scrub:100", "undo"]
        proc, data = self.undo_run("c6-four-segments", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        edit = op_of(data, 0)
        self.assertTrue(edit["ok"], "%r" % (edit["error"],))
        top_after_edit = edit["undo_top"]
        self.assertTrue(top_after_edit, "编辑之后栈顶是空的（编辑没进栈）")
        self.assertEqual(edit["undo_depth"], 1)
        self.assertEqual(edit["undo_cursor"], 1)
        self.assertEqual(edit["undo_record_calls"], 1, "一次编辑应当恰好一次 record()")
        self.assertEqual(edit["undo_dangling_deltas"], 0, "有 delta 落在事务外")
        for index, op in enumerate(data["results"][1:4], start=1):
            self.assertEqual(op["kind"], "scrub", "op %d 不是擦洗：%r" % (index, op["kind"]))
            self.assertTrue(op["ok"], "%r" % (op["error"],))
            self.assertFalse(op["edit"]["wrote_edit"], "擦洗写进了编辑数据：%r" % (op,))
            self.assertEqual(op["undo_depth"], 1, "第 %d 段擦洗把栈的层数动了" % index)
            self.assertEqual(op["undo_cursor"], 1, "第 %d 段擦洗把游标动了" % index)
            self.assertEqual(op["undo_top"], top_after_edit, "第 %d 段擦洗改了栈顶内容" % index)
            self.assertEqual(op["undo_record_calls"], 1, "第 %d 段擦洗多叫了一次 record()" % index)
            self.assertEqual(op["undo_dangling_deltas"], 0, "第 %d 段擦洗有 delta 落在事务外" % index)
        # 四段之后那条编辑**仍然**可撤销（栈顶没被擦洗动过 —— 这是四段的最终判据）
        undo = op_of(data, 4)
        self.assertEqual(undo["undo_top_before"], top_after_edit, "擦洗之后栈顶变了")
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "撤销没有回到编辑前")
        print("[t17] 判据6 四段：depth 1/1/1/1、cursor 1/1/1/1、record_calls 1/1/1/1、栈顶 %d 字节四段逐字相同；"
              "四段之后撤销仍然生效" % len(top_after_edit))

    def test_6_pure_timeline_scrub_leaves_the_stack_empty(self):
        """纯擦洗那条出口（--timeline-scrub，没有编辑）：栈的四个数恒 0 —— 一步都没压。"""
        proc, data = timeline_dump("c6-timeline-scrub", self.model, self.source,
                                   "--profile", "none", "--timeline-scrub", "100,5,100")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["schema"], TIMELINE_SCHEMA)
        self.assertTrue(data["edit_unchanged"], "擦洗改了编辑数据")
        self.assertEqual(data["undo_depth"], 0, "擦洗往栈里压了东西")
        self.assertEqual(data["undo_cursor"], 0, "擦洗动了游标")
        self.assertEqual(data["undo_record_calls"], 0, "擦洗调了 record()")
        self.assertEqual(data["undo_dangling_deltas"], 0)
        self.assertEqual(data["edit_graph"], "graph=absent")
        print("[t17] 判据6 纯擦洗 100,5,100：undo_depth=0 cursor=0 record_calls=0（requests=%d）"
              % len(data["requests"]))

    def test_6_the_write_edit_injection_is_still_caught_and_does_not_enter_the_stack(self):
        """票 15 那条注入留着：$MMDM_TIMELINE_WRITE_EDIT 让擦洗**直接**写一个键。

        它是"擦洗写了编辑数据"这条失败路（rc=1，已有）；同时它**不是**"擦洗进了撤销栈"
        （那条失败路由源码级反证跑，见票面 §Comments 的三条）—— 两种坏法不许混成一种。
        """
        proc, data = timeline_dump("c6-write-edit-injection", self.model, self.source,
                                   "--profile", "none", "--timeline-scrub", "2",
                                   env={"MMDM_TIMELINE_WRITE_EDIT": "2"})
        self.assertEqual(proc.returncode, 1, "注入之后没有判红：%s" % text_of(proc))
        self.assertFalse(data["edit_unchanged"], "注入写了一个键，摘要却没变")
        self.assertIn("擦洗**写进了编辑数据**", data["error"] + text_of(proc),
                      data["error"])
        self.assertEqual(data["undo_depth"], 0, "直接写那条路居然进了撤销栈")
        self.assertEqual(data["undo_record_calls"], 0, "直接写那条路居然调了 record()")
        print("[t17] 判据6 注入 MMDM_TIMELINE_WRITE_EDIT=2：rc=1（摘要 %s -> %s），而栈仍然是 0/0"
              % (data["edit_before_sha256"][:16], data["edit_after_sha256"][:16]))


# ---------------------------------------------------------------- 判据 7：事务边界

class TransactionBoundaryTest(UndoCase):
    """一次手势 = 一次事务 = 恰好一次缝调用（E4 的实测在这里变成一条会失败的判据）。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # 设计轮的几何探针（票 17 的 obs4.py）：手柄中点从 dump 自己的几何里取，不猜像素。
        probe, data = gizmo_dump("c7-probe", ["pick:600,150", "hit:translate:640,150"], model=cls.model)
        if data is None:
            raise AssertionError("几何探针没有落到 JSON：%s" % text_of(probe))
        midpoint = None
        for candidate in data["results"][1]["handle_hit"]["candidates"]:
            if candidate["name"] == "translate_x":
                start, end = candidate["screen_a"], candidate["screen_b"]
                midpoint = (int(round((start[0] + end[0]) / 2.0)), int(round((start[1] + end[1]) / 2.0)))
        if midpoint is None:
            raise AssertionError("探针里没有 translate_x 候选：%r" % (data["results"][1],))
        cls.press = midpoint

    def grab_ops(self):
        x, y = self.press
        return ["pick:600,150", "grab:translate:world:axis:0:%d,%d:%d,%d" % (x, y, x + 100, y)]

    def test_7_one_gesture_is_one_transaction(self):
        """grab（press+move+release）整跑：缝**恰好**被调用一次、栈**恰好**多一条。

        会失败的路：在 move() 里也写回 ⇒ 缝调用计数 2 ⇒ 红（源码级反证，见票面 §Comments）。
        """
        proc, data = self.undo_run("c7-grab", self.grab_ops(), motion=None)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["violation"], "", data["violation"])
        self.assertEqual(seam_calls(data), 1, "一次手势里缝被调用了 %d 次" % seam_calls(data))
        grab = op_of(data, 1)
        self.assertEqual(grab["kind"], "grab")
        self.assertTrue(grab["edit"]["attempted"], "grab 没有走到缝")
        self.assertTrue(grab["edit"]["wrote_edit"], "grab 什么都没写？%r" % (grab["edit"],))
        self.assertEqual(grab["undo_depth"], 1, "一次手势不是一条事务（depth=%d）" % grab["undo_depth"])
        self.assertEqual(grab["undo_cursor"], 1)
        self.assertEqual(grab["undo_record_calls"], 1, "一次手势里 record() 被叫了 %d 次"
                         % grab["undo_record_calls"])
        self.assertEqual(grab["undo_dangling_deltas"], 0, "有 delta 落在事务外")
        print("[t17] 判据7 grab：缝调用 %d 次、depth=1、record_calls=1（像素 %s）"
              % (seam_calls(data), self.press))

    def test_7_undo_and_redo_move_the_cursor_only(self):
        """undo/redo **自身不压栈**：depth 与 record_calls 不变、栈顶逐字回来、摘要跟着来去。"""
        ops = self.grab_ops() + ["undo", "redo"]
        proc, data = self.undo_run("c7-grab-undo-redo", ops, motion=None)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        grab, undo, redo = op_of(data, 1), op_of(data, 2), op_of(data, 3)
        top_after_grab = grab["undo_top"]
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        self.assertEqual(undo["undo_depth"], 1, "撤销自己压了一条（depth=%d）" % undo["undo_depth"])
        self.assertEqual(undo["undo_cursor"], 0)
        self.assertEqual(undo["undo_top"], "", "撤销之后栈顶应当为空")
        self.assertEqual(undo["undo_record_calls"], grab["undo_record_calls"], "撤销调了 record()")
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"], "撤销没有回到装载摘要")
        self.assertTrue(redo["ok"], "%r" % (redo["error"],))
        self.assertEqual(redo["undo_depth"], 1, "重做自己压了一条")
        self.assertEqual(redo["undo_cursor"], 1)
        self.assertEqual(redo["undo_top"], top_after_grab, "重做之后栈顶字节与当初不同")
        self.assertEqual(redo["undo_digest_after"], undo["undo_digest_before"], "重做没有回到撤销前的摘要")
        self.assertEqual(redo["undo_record_calls"], grab["undo_record_calls"], "重做调了 record()")
        print("[t17] 判据7 undo/redo：depth 恒 1、record_calls 恒 %d、栈顶 %d 字节逐字回来"
              % (grab["undo_record_calls"], len(top_after_grab)))

    def test_7_a_no_op_gesture_does_not_push_an_entry(self):
        """0 条 delta 的事务**不压栈**：同一条 setkey 再来一次是 no-op ⇒ depth 与 record_calls 不变。

        会失败的路（源码级）：把 end_gesture() 改成"无论有没有 delta 都 push" ⇒ 擦洗那条四段判据与
        这一条一起红（那是"一次空记录悄悄进历史"的唯一可见面）。
        """
        translation, rotation = "1,2,3", "0,0,0,1"
        ops = [setkey_op(self.delete_bone, 2, translation, rotation),
               setkey_op(self.delete_bone, 2, translation, rotation)]
        proc, data = self.undo_run("c7-noop", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = op_of(data, 0), op_of(data, 1)
        self.assertTrue(first["edit"]["wrote_edit"], "第一次编辑没有写")
        self.assertFalse(second["edit"]["wrote_edit"], "第二次编辑居然改了东西：%r" % (second["edit"],))
        self.assertEqual(second["undo_depth"], 1, "no-op 也被压进了历史（depth=%d）" % second["undo_depth"])
        self.assertEqual(second["undo_cursor"], 1)
        self.assertEqual(second["undo_record_calls"], 1, "no-op 调了 record()")
        self.assertEqual(second["undo_top"], first["undo_top"], "no-op 改了栈顶")
        print("[t17] 判据7 no-op：depth 1（没有空记录进历史）、record_calls 恒 1")


# ---------------------------------------------------------------- 附三条接口判据

class AppendixTest(UndoCase):
    """清单 §3 的三条附判据（各自点名会失败的路）。"""

    def test_appendix_1_the_encode_step_does_not_touch_the_stack(self):
        """附①：**产品字节的编码/写盘**那一步不动栈（record_calls 恰好等于编辑次数、dangling 恒 0）。

        ★ 登记（不许静默）★：今天**没有"存盘动作"这个对象** —— GUI 会话不写盘（工程文件是票 20），
        CLI 的 execute 是"文件进/文件出"、进程里根本没有栈。所以"save 不清栈 / 不压一条"那一半
        **无靶**；这一条测的是它的近邻：每个 op 都编了产品字节（edit.product_sha256），而栈上
        恰好只有两次编辑的两条、一条都没多、也没有 delta 落在事务外。
        会失败的路：编码路径顺手 record() 一条 ⇒ record_calls/dangling 红。
        """
        ops = [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1"),
               delkey_op(self.delete_bone, self.delete_frame),
               "undo", "undo"]
        proc, data = self.undo_run("a1-encode-does-not-push", ops)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        first, second = op_of(data, 0), op_of(data, 1)
        self.assertGreater(first["edit"]["product_bytes"], 0, "编辑没有编出产品字节")
        self.assertGreater(second["edit"]["product_bytes"], 0, "编辑没有编出产品字节")
        self.assertEqual(second["undo_depth"], 2, "两条编辑应当是两条历史（depth=%d）" % second["undo_depth"])
        self.assertEqual(second["undo_record_calls"], 2, "编码/写盘那一步多叫了 record()")
        self.assertEqual(second["undo_dangling_deltas"], 0, "有 delta 落在事务外")
        for index in (2, 3):
            self.assertTrue(op_of(data, index)["ok"], "%r" % (op_of(data, index)["error"],))
        self.assertEqual(op_of(data, 3)["undo_cursor"], 0)
        self.assertEqual(data["edit_after_sha256"], data["edit_before_sha256"], "两次撤销没有回到装载摘要")
        self.assertEqual(op_of(data, 3)["undo_record_calls"], 2, "撤销/编码路径动了 record 计数")
        print("[t17] 附① 两次编辑 + 两次撤销：depth 2、record_calls 恒 2、dangling 0、摘要回到装载值")

    def test_appendix_2_load_is_a_new_session_with_an_empty_stack(self):
        """附②：**不跨会话**（进程结束即丢弃）+ 新会话的栈是空的（两个方向都有正控）。

        * 反例侧：第一次跑做一条编辑（正控：栈**真的**接上了，depth=1）；第二次跑（**新进程**）
          第一条 op 就是 undo ⇒ 必须点名"没有可撤销的一步"且 depth=0 ⇒ 历史没有跨会话。
        * 另一个正控：$MMDM_TIMELINE_SHRINK_LAST_FRAME=1 是**装载期**的编辑 —— 它会进栈（depth>=1），
          所以"depth=0"不是"栈永远不接"。
        会失败的路：栈被持久化到盘上/工程文件里 ⇒ 第二次跑那个 undo 会成功 ⇒ 红。
        """
        proc, data = self.undo_run("a2-first-session",
                                   [setkey_op(self.delete_bone, 2, "1,2,3", "0,0,0,1")])
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["undo_depth"], 1, "正控失败：编辑没有进栈")
        proc2, data2 = self.undo_run("a2-second-session", ["undo"])
        # 新会话里 undo 是一次**点名拒绝**：rc=1（撤销不是一个"跑完了、什么都没做"的动作）。
        self.assertEqual(proc2.returncode, 1, text_of(proc2))
        first = op_of(data2, 0)
        self.assertFalse(first["ok"], "新会话里居然有东西可撤销：%r" % (first,))
        self.assertIn("没有可撤销的一步", first["undo_problem"], first["undo_problem"])
        self.assertEqual(first["undo_depth"], 0, "新会话的栈不是空的（历史跨会话了？）")
        self.assertEqual(first["undo_cursor"], 0)
        self.assertEqual(first["undo_top"], "")
        # 正控二号：装载期的编辑（票 36 的注入）**会**进栈。
        proc3, data3 = timeline_dump("a2-shrink-load-time", self.model, self.source,
                                     "--profile", "none", "--timeline-scrub", "0",
                                     env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1"})
        self.assertEqual(proc3.returncode, 0, text_of(proc3))
        self.assertGreaterEqual(data3["undo_depth"], 1,
                                "装载期的编辑没有进栈 ⇒ 上面那个 depth=0 说明不了'新会话'")
        print("[t17] 附② 新进程的 undo：depth 0 + 点名；装载期编辑（shrink 注入）depth=%d"
              % data3["undo_depth"])

    def test_appendix_3_the_applicable_range_is_named_when_the_carrier_is_not_reproducible(self):
        """附③：载体**不可复现**时，"逐位回到过去"只在**会话内**成立 —— 用例点名这条，不许静默。

        期望值来自盘上那份文件的字节（Python 算）：cam-authored.vmd 重编码是 379 字节、
        源是 416 字节、首差 byte 367 ⇒ 产品字节**不可能**等于源文件。会话内的判据（摘要）照样成立。
        """
        # ★ 票 52：库内副本（assets/mmd-authored/）★ 缺了 ⇒ AssertionError ⇒ **红**，不是 skip。
        cam = mmd_authored(*CAM_REL)
        proc, data = gizmo_dump("a3-cam-authored", [setkey_op("センター", 2, "1,2,3", "0,0,0,1"), "undo"],
                                model=self.model, motion=cam)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertIsNotNone(data)
        edit, undo = op_of(data, 0), op_of(data, 1)
        self.assertTrue(edit["ok"], "%r" % (edit["error"],))
        self.assertTrue(edit["edit"]["carrier_not_reproducible"],
                        "这份文件不可复现，会话却没有点名：%r" % (edit["edit"]["carrier_checked"],))
        self.assertIn("motion_edit.source_not_reproducible", edit["edit"]["carrier_problem"])
        self.assertTrue(undo["ok"], "%r" % (undo["error"],))
        # 会话内：逐位回到过去**成立**（摘要是一句话）。
        self.assertEqual(undo["undo_digest_after"], data["edit_before_sha256"],
                         "会话内的摘要没有回到编辑前")
        # 会话外：产品字节**不可能**等于源文件 —— 这条适用域要点名，不许读成"逐位回到过去"。
        self.assertNotEqual(undo["undo_product_sha256"], file_sha256(cam),
                            "不可复现的载体居然给出了与源文件逐位相同的产品字节 —— 那这条适用域就该重写")
        print("[t17] 附③ cam-authored.vmd：会话摘要回来（%s），而产品 %d 字节 sha256=%s != 源文件 %d 字节 %s"
              "（首差 byte 367；逐位回到过去只在会话内成立）"
              % (undo["undo_digest_after"][:16], undo["undo_product_bytes"],
                 undo["undo_product_sha256"][:16], os.path.getsize(cam), file_sha256(cam)[:16]))


# ---------------------------------------------------------------- 摘要的覆盖面（票 17 提交 1）

class EditDigestCoverageTest(unittest.TestCase):
    """① Scene::camera_keyframes 进摘要 ② 图那一格是**点名的** ③ 票 15 那一行字面值重记一次。"""

    def test_scene_camera_track_is_in_the_digest(self):
        """会失败的路：不纳入 Scene::camera_keyframes ⇒ 两份**只有相机段不同**的动作给出同一个摘要。

        期望值来自 Python 按字节改的那份副本（不是实现自己印的数）：只动一个相机记录的
        distance（4 字节 float），别的字节一个都不动。
        """
        os.makedirs(TMP, exist_ok=True)
        parsed = read_vmd(PENDULUM_VMD)
        self.assertGreaterEqual(len(parsed["cameras"]), 1, "这份夹具里一个相机键都没有：判据没有靶")
        original = os.path.join(TMP, "digest-camera-original.vmd")
        control = os.path.join(TMP, "digest-camera-control.vmd")     # 逐字节副本（不改）
        edited = os.path.join(TMP, "digest-camera-edited.vmd")       # 改一个相机键
        shutil.copyfile(PENDULUM_VMD, original)
        shutil.copyfile(PENDULUM_VMD, control)
        data = bytearray(parsed["bytes"])
        record = parsed["cameras"][0]["record_offset"]
        old = struct.unpack_from("<f", data, record + 4)[0]
        struct.pack_into("<f", data, record + 4, old + 5.0)
        with open(edited, "wb") as handle:
            handle.write(bytes(data))
        proc_a, dump_a = timeline_dump("digest-camera-a", PENDULUM_PMX, original, "--timeline-scrub", "0")
        proc_b, dump_b = timeline_dump("digest-camera-b", PENDULUM_PMX, control, "--timeline-scrub", "0")
        proc_c, dump_c = timeline_dump("digest-camera-c", PENDULUM_PMX, edited, "--timeline-scrub", "0")
        for proc in (proc_a, proc_b, proc_c):
            self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(dump_b["edit_before_sha256"], dump_a["edit_before_sha256"],
                         "逐字节副本给出了不同的摘要 ⇒ 判据的对照坏了")
        self.assertNotEqual(dump_c["edit_before_sha256"], dump_a["edit_before_sha256"],
                            "只改了相机段的一个 float，摘要却不变 ⇒ Scene::camera_keyframes 没进摘要"
                            "（票 16 §16.6 的那个缺口又回来了）")
        self.assertEqual(dump_a["edit_graph"], "graph=absent", "图那一格不是点名的取值")
        print("[t17] 摘要①：原 %s / 逐字节副本 %s / 改一个相机键 %s"
              % (dump_a["edit_before_sha256"][:16], dump_b["edit_before_sha256"][:16],
                 dump_c["edit_before_sha256"][:16]))

    def test_the_graph_slot_is_named_and_the_ticket_15_literal_is_rerecorded(self):
        """图那一格是**点名的** graph=absent（不是空字节）；票 15 那一行字面值重记一次。

        旧值 e6cd3286…（mmdm.edit-digest/1、不覆盖场景相机轨、也没有图那一格）**由票 17 提交 1 取代**；
        新值钉在下面（理由与两值见 docs/build/qt-gui.md §21.2 与本文件头部）。
        会失败的路：图那一格用空串冒充"没有这一格"（摘要值随之改变 ⇒ 这条红）、
        或者谁把场景相机轨那一格又摘掉（同上）。
        """
        proc, data = timeline_dump("digest-pendulum-scrub5", PENDULUM_PMX, PENDULUM_VMD,
                                   "--timeline-scrub", "5")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(data["edit_graph"], "graph=absent",
                         "图那一格不是点名的取值：%r" % (data["edit_graph"],))
        self.assertEqual(data["edit_before_sha256"], PENDULUM_EDIT_DIGEST_AFTER_TICKET_17,
                         "票 15 那一行重记的新值与实测不一致：%s" % data["edit_before_sha256"])
        self.assertEqual(data["edit_after_sha256"], PENDULUM_EDIT_DIGEST_AFTER_TICKET_17)
        self.assertTrue(data["edit_unchanged"])
        self.assertEqual(data["undo_depth"], 0)
        print("[t17] 摘要②③：edit_digest() = %s（旧值 e6cd3286… 由票 17 提交 1 取代）、edit_graph=%s"
              % (data["edit_before_sha256"][:16], data["edit_graph"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)


