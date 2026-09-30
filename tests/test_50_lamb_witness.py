#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 50：标准动作 lamb（.dsh/lamb/lamb-long.vmd）—— 与 miku **同一条规矩**：缺了就**红**，绝不 skip。

用户 2026-09-29 的决定：miku = **完整人物模型**的标准用例，lamb = **标准动作**的样板（配对使用）。
这份动作**不进 git**（第三方动作：分发条件不允许再配布），但**禁止 skip** —— 不在本机 ⇒ **报红**，
并要求测试者去 https://bowlroll.net/file/30717 下载（★ **密码在视频简介**里：
https://www.nicovideo.jp/watch/sm22498017 ★）。

本文件钉三件事，每条都有**会失败的路径**：

  1. ★ 政策本身 ★（TheStandardMotionIsRequiredNotSkippedTest —— **不需要** lamb 在本机就能跑）：
     缺了 ⇒ RequiredAssetMissing（AssertionError ⇒ 一条**失败**；不是 SkipTest ⇒ 不会被
     [SKIP-CENSUS] 当成「少跑了一条」）、显式指定**权威且不回落到猜测**、红的话里**两条 URL 都在**
     且候选表齐全、这份动作**必须被 git 忽略**（否则某次 git add -A 就把它提交了）。
     会失败的路：把 require_lamb() 改成 skipTest / 删掉消息里的两条链接 / 删掉候选表。
  2. ★ 缺席模拟（换机器的同一招，票 28）★ TheMissingWitnessSimulationIsRedTest：
     把 tests/ + tools/dsh_root.py 拷到**仓库外**，并让 $MMDM_LAMB_FILE 指向不存在的路径 ⇒
     在拷贝出来的那棵树里跑本文件的**在场**那一类 ⇒ 必须**红**（rc != 0、不是 skip），
     且原始输出里**两条 URL 都在**、候选表逐条齐全。会失败的路：任何一处退化成 skip。
  3. ★ 在场 ⇒ 真读它 ★ TheLambMotionIsReadTest：用**我们自己的读取器**（build/mmdm.exe 的 inspect、
     build/mmdm_io_selftest.exe 的文件级读侧、motion_delete_key 的文件级复现承诺）读它，报出结构事实
     （记录数 / 段数 / 相机段有无 / 是否有非规范块 / 非法名），并把 **sha256 记账**进用例：
     ★ 换一份文件（哪怕只是短骨变体）⇒ 这里的断言必须红 ★。

「非规范块」在这份文件上有**两个**事实（都报，别混为一谈）：
  * **64 字节插值块**：规范形状见 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block（票 25；
    同一个公式在 tests/test_20_project_file.py 里有 Python 镜像，本文件照抄它，并用**入库的 fixture**
    做正控）—— 实测 lamb-long.vmd **15037/15037 条骨键都与规范块不同**（这份文件的写侧把滑窗里那些
    「非参数」位置填成了别的值），于是我们的读侧为**每一条**骨键都保留原字节
    （VmdBoneKey::raw_interpolation）。它读出来的曲线是**对的**（通道值落在同一些位置上），
    只是字节形状不是我们写侧会产出的那一种。
  * **文件级**：这份文件比规范**短 4 字节** —— 自阴影段之后少了一个 IK 段的计数（int32），
    所以严格的文件级读侧（io::read_vmd_file）**读不完**它（原始输出见 TheLambMotionIsReadTest）。

★ 第三方文本 ★：这份动作旁边有作者随包的 Read me（同样在 .dsh/ 下、同样不入库）。本文件**不引用它的
任何内容**（纪律：不许把第三方文本转记进受版本控制的文件）；「为什么它不可入库」在
tests/ground_truth.py 的 _lamb_missing_details() 里只写一句结论。
"""
import contextlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

import ground_truth as gt   # noqa: E402  —— 不可提交资产的定位器（唯一实现；lamb 与 miku 同一份）
import dsh_root             # noqa: E402  —— .dsh/ 寻址的唯一实现（经 ground_truth 已在 sys.path 上）

# 被测二进制（工作树里没有 build/ 时用环境变量指到主检出的那一份；与既有用例同一形状）。
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
IO_SELFTEST = os.environ.get("MMDM_IO_SELFTEST") or os.path.join(ROOT, "build", "mmdm_io_selftest.exe")
#: 仓库内的样机模型：读一份动作需要一个模型实例（inspect 的 --model 是必填）。
MODEL = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.pmx")
#: 仓库内的样机动作：用来给「规范插值块」的镜像判据做**正控**（我们自己的写侧产出的是规范块）。
FIXTURE_MOTION = os.path.join(ROOT, "assets", "fixtures", "single-leg-ik.vmd")
TMP = os.path.join(ROOT, "build", "test-tmp", "t50")

# ---- 记账：这份标准件的**字节事实**（换一份文件就在这里红）----------------------------------
LAMB_LONG_BYTES = 1718144
LAMB_LONG_SHA256 = "90d012e94a8879c77bdc93c63a5dd4ab83f8325325e4666e9147c13a9832e0e2"
LAMB_LONG_BONE_KEYS = 15037
LAMB_LONG_BONE_TRACKS = 219
LAMB_LONG_MORPH_KEYS = 2129
LAMB_LONG_MORPH_TRACKS = 98
LAMB_LONG_CAMERA_KEYS = 0
LAMB_LONG_IK_KEYS = 0
LAMB_LONG_MAX_FRAME = 7191
LAMB_LONG_FPS = 30
LAMB_LONG_TARGET_MODEL = "真田幸村没第二ver.1."
#: 与规范插值块**不同**的骨键条数（实测：**每一条**）。
LAMB_LONG_NONCANONICAL_BLOCKS = 15037
#: 非法（严格 CP932 解不出来 / NUL 之后有残串）的定长名字段条数（实测：0）。
LAMB_LONG_ILLEGAL_NAMES = 0

# ---- 另一个变体（**不是**标准件）的字节事实：只作诊断，注明它不是本用例的那一份 ---------------
LAMB_SHORT_BYTES = 1718255
LAMB_SHORT_SHA256 = "98934aac5067f815e7b46cc5aaab36e846c4064e2ea6171cae969c6cb3ee36b9"
LAMB_SHORT_BONE_KEYS = 15038

# VMD 的定长布局（本文件自己的独立字节读取器用；与 src/io/vmd_file.cpp 的常量同一批）。
VMD_HEADER = 50
BONE_STRIDE, MORPH_STRIDE, CAMERA_STRIDE, LIGHT_STRIDE, SELF_SHADOW_STRIDE = 111, 23, 61, 28, 9
NAME_FIELD = 15
BONE_BLOCK_OFFSET = 47          # 名字 15 + 帧 4 + 平移 12 + 旋转 16
INTERPOLATION_SIZE = 64


# =====================================================================================
# 小工具
# =====================================================================================

@contextlib.contextmanager
def env(**values):
    """临时改环境变量（None = 删掉它），无论成败都还原。"""
    saved = {name: os.environ.get(name) for name in values}
    try:
        for name, value in values.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def tmp_path(*parts):
    os.makedirs(TMP, exist_ok=True)
    return os.path.join(TMP, *parts)


sha256_of = hashing.sha256_file   # 唯一实现在 tools/hashing.py（只算字节；ADR-0016）


def git_ignores(relpath):
    """git 是否忽略 relpath；返回 (是否忽略, 说明)。git 跑不起来也算**不忽略**（要人来决定）。"""
    try:
        done = subprocess.run(["git", "check-ignore", "-q", relpath], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "git 跑不起来（%s）—— 无法证明它被忽略，而这必须被证明" % exc
    if done.returncode == 0:
        return True, "git check-ignore 认得它"
    if done.returncode == 1:
        return False, "git check-ignore 不认识它（returncode=1 = 没被任何规则忽略）"
    return False, "git check-ignore 异常退出 rc=%d：%s" % (done.returncode, done.stderr.strip())


def run_mmdm(*args, timeout=900):
    if not os.path.isfile(MMDM):
        raise AssertionError("缺少 mmdm.exe（用 $MMDM_EXE 指到主检出的那一份，或先跑 "
                             "cmd //c tools\\build.bat）：%s" % MMDM)
    return subprocess.run([MMDM] + list(args), cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def run_io_selftest(path, tag):
    """src/io 自己的文件级自检：会把额外参数当样机，做 read_vmd_file -> write_vmd 的逐字节往返。"""
    if not os.path.isfile(IO_SELFTEST):
        raise AssertionError("缺少 mmdm_io_selftest.exe（文件级读侧的唯一入口；用 $MMDM_IO_SELFTEST 指到"
                             "主检出的那一份，或先跑 cmd //c tools\\build.bat）：%s" % IO_SELFTEST)
    out_dir = tmp_path("io-selftest-" + tag)
    os.makedirs(out_dir, exist_ok=True)
    return subprocess.run([IO_SELFTEST, out_dir, path], cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)


def motion_summary(info):
    """一行话的结构事实（失败话里只用它，别把整份 motion（15037 条键）倒进日志）。"""
    return ("骨 %d 帧键 / %d 轨、形态 %d 帧键 / %d 轨、相机 %d、IK %d、末帧 %d、fps %s、target=%r"
            % (info["bone_keyframe_count"], info["bone_track_count"], info["morph_keyframe_count"],
               info["morph_track_count"], info["camera_keyframe_count"], info["ik_track_count"],
               info["max_frame"], info["preferred_fps"], info["target_model_name"]))


def inspect_json(motion):
    """用我们自己的读取器把一份动作读进来（inspect --format json）。"""
    done = run_mmdm("inspect", "--model", MODEL, "--motion", motion, "--format", "json")
    if done.returncode != 0:
        raise AssertionError("inspect 读不动 %s（rc=%d）：\n%s\n%s"
                             % (motion, done.returncode, done.stdout[-2000:], done.stderr[-2000:]))
    return json.loads(done.stdout)


# =====================================================================================
# 独立的字节级读取器（给上面那三样事实做**交叉核对**；不是产品的一部分）
#
# 为什么自己写一份：记录数能问产品（inspect）、文件级读侧能问产品（mmdm_io_selftest.exe /
# motion_delete_key），但 **段数 / 缺了哪一段 / 非规范块条数 / 非法名字段条数** 产品在 CLI 上不直接
# 给数字。所以这里按 VMD 的定长布局走一遍字节；凡产品也给了数的就**逐条对账**（对不上就红 ——
# 「两份实现不一致」本身就是最该被看见的那条信息）。
# =====================================================================================

def canonical_interpolation_block(block):
    """64 字节插值块的**规范形状**（票 25 的滑窗布局；16 个主值 + 其余为 0）。

    与 src/io/vmd_file.cpp 的 canonical_bone_interpolation_block 是同一个公式，也是
    tests/test_20_project_file.py 里那份 Python 镜像（照抄；它当年是按一份真实产物校准的 ——
    历史触发点；见证已按政策移除，数字不可再生、不再作为判据）。
    正控在下面 TheLambMotionIsReadTest 里：**我们自己写侧产出的** fixture 动作的块必须判等。
    """
    if len(block) != INTERPOLATION_SIZE:
        raise AssertionError("插值块必须是 %d 字节，拿到 %d" % (INTERPOLATION_SIZE, len(block)))
    curves = [tuple(block[ch * 16 + k] for k in (0, 4, 8, 12)) for ch in range(4)]
    xx1, yx1, zx1, rx1 = (curve[0] for curve in curves)
    xy1, yy1, zy1, ry1 = (curve[1] for curve in curves)
    xx2, yx2, zx2, rx2 = (curve[2] for curve in curves)
    xy2, yy2, zy2, ry2 = (curve[3] for curve in curves)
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


def canonical_name_field(field):
    """定长名字段是不是**规范**的：CP932 严格解得出，且 NUL 之后全是 0。"""
    text = field.split(b"\x00")[0]
    try:
        text.decode("cp932")
    except UnicodeDecodeError:
        return False
    return not field[len(text) + 1:].strip(b"\x00")


def read_vmd_structure(path):
    """按字节走一遍：段计数 / 有记录的段 / 缺的段 / 非规范插值块 / 非法名字段。"""
    data = open(path, "rb").read()
    result = {"bytes": len(data), "sha256": hashing.sha256_bytes(data)}
    off = VMD_HEADER
    counts, with_records, empty_sections, missing = {}, [], [], []
    noncanonical = illegal = 0
    frames = []
    for name, stride in (("bone", BONE_STRIDE), ("morph", MORPH_STRIDE), ("camera", CAMERA_STRIDE),
                         ("light", LIGHT_STRIDE), ("self_shadow", SELF_SHADOW_STRIDE)):
        if off + 4 > len(data):
            missing.extend([name, "ik"])
            break
        count = struct.unpack_from("<i", data, off)[0]
        off += 4
        counts[name] = count
        if count:
            with_records.append(name)
        else:
            empty_sections.append(name)
        if name == "bone":
            for _ in range(count):
                record = data[off:off + BONE_STRIDE]
                if not canonical_name_field(record[:NAME_FIELD]):
                    illegal += 1
                if canonical_interpolation_block(
                        record[BONE_BLOCK_OFFSET:BONE_BLOCK_OFFSET + INTERPOLATION_SIZE]) != \
                        record[BONE_BLOCK_OFFSET:BONE_BLOCK_OFFSET + INTERPOLATION_SIZE]:
                    noncanonical += 1
                frames.append(struct.unpack_from("<i", record, NAME_FIELD)[0])
                off += BONE_STRIDE
        elif name == "morph":
            for _ in range(count):
                if not canonical_name_field(data[off:off + NAME_FIELD]):
                    illegal += 1
                off += MORPH_STRIDE
        else:
            off += count * stride
    else:
        # 五个段都读到了：表示枠（IK）段的计数还在不在？
        if off + 4 > len(data):
            missing.append("ik")
        else:
            count = struct.unpack_from("<i", data, off)[0]
            off += 4
            counts["ik"] = count
            if count:
                with_records.append("ik")
            else:
                empty_sections.append("ik")
    result["section_counts"] = counts
    result["sections_with_records"] = with_records
    result["sections_declared_empty"] = empty_sections
    result["sections_missing"] = missing
    result["consumed"] = off
    result["bytes_left"] = len(data) - off
    result["noncanonical_interpolation_blocks"] = noncanonical
    result["illegal_name_fields"] = illegal
    result["bone_frames"] = (min(frames), max(frames)) if frames else None
    return result


def first_bone_blocks(path, count):
    """一份 VMD 开头 count 条骨键的 64 字节插值块（正控用）。"""
    data = open(path, "rb").read()
    total = struct.unpack_from("<i", data, VMD_HEADER)[0]
    blocks = []
    for index in range(min(count, total)):
        start = VMD_HEADER + 4 + index * BONE_STRIDE + BONE_BLOCK_OFFSET
        blocks.append(data[start:start + INTERPOLATION_SIZE])
    return blocks


# =====================================================================================
# 一、政策本身（**不需要** lamb 在本机）
# =====================================================================================

class TheStandardMotionIsRequiredNotSkippedTest(unittest.TestCase):
    """缺了必须**红**：不是 skip、回落不许、红的话必须能带人走完修复（两条链接 + 全部候选）。"""

    def test_the_missing_asset_error_is_a_failure_not_a_skip(self):
        self.assertTrue(issubclass(gt.RequiredAssetMissing, AssertionError),
                        "缺资产必须是 AssertionError（一条失败），不是某种警告")
        self.assertFalse(issubclass(gt.RequiredAssetMissing, unittest.SkipTest),
                         "缺资产**不许**是 SkipTest —— 那就是 skip 了，而这一条被明令禁止")

    def test_explicit_file_that_is_wrong_turns_red_with_both_urls(self):
        bogus = tmp_path("no-such-lamb.vmd")
        with env(**{gt.LAMB_FILE_ENV: bogus}):
            with self.assertRaises(gt.RequiredAssetMissing) as caught:
                gt.require_lamb()
        message = str(caught.exception)
        self.assertIn(gt.LAMB_FILE_ENV, message)
        self.assertIn(bogus, message)
        self.assertIn("显式指定却不在", message)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message, "红的话里必须有下载入口")
        self.assertIn(gt.LAMB_PASSWORD_URL, message, "红的话里必须有**密码所在的那条视频**")
        self.assertIn("怎么补", message)
        self.assertIn("为什么不像别的资产那样 skip", message)
        self.assertIn("->", message, "必须列出找过的候选")

    def test_explicit_directory_that_is_wrong_turns_red_and_does_not_fall_through(self):
        """显式指定**权威**：指错了就红，**绝不**偷偷回落到祖先里那份真文件。"""
        empty = tempfile.mkdtemp(prefix="t50-lamb-empty-")
        self.addCleanup(shutil.rmtree, empty, ignore_errors=True)
        with env(**{gt.LAMB_FILE_ENV: None, gt.LAMB_DIR_ENV: empty}):
            self.assertIsNone(gt.lamb_path(),
                              "显式指定的目录里没有 lamb-long.vmd 时，lamb_path() 必须返回 None（不回落）")
            with self.assertRaises(gt.RequiredAssetMissing) as caught:
                gt.require_lamb()
        message = str(caught.exception)
        self.assertIn(gt.LAMB_DIR_ENV, message)
        self.assertIn("显式指定却不在", message)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message)
        self.assertIn(gt.LAMB_PASSWORD_URL, message)

    def test_no_override_and_no_candidate_turns_red_with_both_urls_and_every_candidate(self):
        """没人显式指定、候选里也没有 ⇒ 红，且话里带**两条**链接 + 找过的**全部**候选。"""
        lonely = tempfile.mkdtemp(prefix="t50-lamb-lonely-")
        self.addCleanup(shutil.rmtree, lonely, ignore_errors=True)
        with env(**{gt.LAMB_FILE_ENV: None, gt.LAMB_DIR_ENV: None, dsh_root.MAIN_ROOT_ENV: None}):
            # ANCESTOR_LOOKUPS 归零：否则从本机的临时目录往上走也可能撞见真的 .dsh/（那是**功能**）。
            # 候选表必须在**同一个补丁下**算（否则拿 6 级祖先去对一张只有 1 条的表）。
            with mock.patch.object(gt, "ANCESTOR_LOOKUPS", 0):
                with self.assertRaises(gt.RequiredAssetMissing) as caught:
                    gt.require_lamb(anchor=lonely)
                candidates = gt.lamb_candidates(anchor=lonely)
        message = str(caught.exception)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, message)
        self.assertIn(gt.LAMB_PASSWORD_URL, message)
        self.assertIn("怎么补", message)
        self.assertIn("为什么不像别的资产那样 skip", message)
        self.assertIn("lamb-long.vmd", message)
        self.assertGreaterEqual(message.count("->"), 1, "必须列出找过的候选")
        for _label, path in candidates:
            self.assertIn(path, message, "候选表里少了：%s" % path)

    def test_the_standard_motion_cannot_be_committed(self):
        """★ 法律/许可护栏 ★ 整份 .dsh/lamb/ 都必须进不去仓库（含旁边的第三方 Read me 与短骨变体）。"""
        for name in ("lamb-long.vmd", "Read me.txt", gt.LAMB_SHORT_VARIANT_NAME):
            relpath = os.path.join(".dsh", "lamb", name)
            ignored, why = git_ignores(relpath)
            self.assertTrue(ignored,
                            "%s 必须被 git 忽略（%s）。这份动作不可入库（分发条件不允许再配布），"
                            "提交它 = 违反许可。检查 .gitignore 里那条 .dsh 规则还在不在。" % (relpath, why))


# =====================================================================================
# 二、缺席模拟（票 28 的换机器招）：仓库外的 tests/ + 显式指向不存在的路径 ⇒ **必须红**
# =====================================================================================

def copy_a_repo_shaped_tree_out_of_the_repo(destination):
    """在仓库外造一棵**仓库形状**的最小树：<destination>/tests/ + <destination>/tools/。

    为什么是「仓库形状」而不是把 tests/ 摊平：ground_truth.py 按「本测试树的**仓库根**」去找那份唯一
    实现（os.path.join(dirname(tests), "tools")）—— 摊平到 <tmp>/ 下会让它去找 <tmp>/../tools。
    于是这棵树 = 一个干净克隆的等价物：tests/ 有，tools/dsh_root.py 与 tools/hashing.py 有，
    **没有 .dsh/**，也不是 git 仓库。
    """
    tests_dir = os.path.join(destination, "tests")
    tools_dir = os.path.join(destination, "tools")
    os.makedirs(tests_dir, exist_ok=True)
    os.makedirs(tools_dir, exist_ok=True)
    for name in sorted(os.listdir(HERE)):
        if name.endswith(".py"):
            shutil.copyfile(os.path.join(HERE, name), os.path.join(tests_dir, name))
    for name in ("dsh_root.py", "hashing.py"):
        shutil.copyfile(os.path.join(ROOT, "tools", name), os.path.join(tools_dir, name))
    return tests_dir


class TheMissingWitnessSimulationIsRedTest(unittest.TestCase):
    """★ 反证 ★ 换一台机器（仓库外的一棵树 + 一个指错的文件级覆盖）⇒ **红**，不是 skip。

    会失败的路：把 require_lamb() 改成 skipTest / 缺了不抛 / 抛的不是 AssertionError ⇒
    子进程的 rc 会变成 0（unittest 对 skip 也是 rc=0）⇒ 本类当场红。
    """

    CHILD_CASE = "test_50_lamb_witness.TheLambMotionIsReadTest"

    def test_a_copied_tree_outside_the_repo_with_a_bogus_override_is_red(self):
        tmp = tempfile.mkdtemp(prefix="t50-lamb-sim-")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        tests_dir = copy_a_repo_shaped_tree_out_of_the_repo(tmp)
        bogus = os.path.join(tmp, "no-such-lamb.vmd")
        child_env = dict(os.environ)
        for name in (gt.LAMB_DIR_ENV, dsh_root.MAIN_ROOT_ENV):
            child_env.pop(name, None)
        child_env[gt.LAMB_FILE_ENV] = bogus
        done = subprocess.run([sys.executable, "-m", "unittest", "-v", self.CHILD_CASE],
                              cwd=tests_dir, env=child_env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=1200)
        output = (done.stdout or "") + (done.stderr or "")
        # 候选表：与子进程**同一份寻址实现**（anchor = 那棵拷贝树；显式覆盖是权威的那一条）。
        with env(**{gt.LAMB_FILE_ENV: bogus, gt.LAMB_DIR_ENV: None, dsh_root.MAIN_ROOT_ENV: None}):
            candidates = gt.lamb_candidates(anchor=tmp)   # 子进程的 anchor = 那棵拷贝树的根
        self.assertNotEqual(done.returncode, 0,
                            "缺席模拟必须是一条**失败**（rc != 0），实际 rc=0：\n" + output)
        self.assertIn("FAILED (", output, "red 应当是 unittest 的失败/错误，而不是跳过：\n" + output)
        self.assertNotIn("OK (skipped", output, "缺了标准动作**不许** skip：\n" + output)
        self.assertNotIn("SkipTest", output, "缺了标准动作**不许** skip：\n" + output)
        self.assertIn("RequiredAssetMissing", output, "红的类型必须是 RequiredAssetMissing：\n" + output)
        self.assertIn(gt.LAMB_DOWNLOAD_URL, output, "红的话里必须有下载入口：\n" + output)
        self.assertIn(gt.LAMB_PASSWORD_URL, output, "红的话里必须有**密码所在的那条视频**：\n" + output)
        self.assertIn("怎么补", output, "红的话里必须给出怎么补：\n" + output)
        self.assertIn("为什么不像别的资产那样 skip", output, "红的话里必须说明它为什么不 skip：\n" + output)
        self.assertIn(bogus, output, "红的话里必须点名那个显式指定的路径：\n" + output)
        self.assertGreaterEqual(output.count("->"), len(candidates),
                                "候选表要逐条齐全（%d 条）：\n%s" % (len(candidates), output))
        for _label, path in candidates:
            self.assertIn(path, output, "候选表里少了 %s：\n%s" % (path, output))


# =====================================================================================
# 三、在场 ⇒ 真读它（缺 ⇒ setUpClass 红，并把两条链接打出来）
# =====================================================================================

class TheLambMotionIsReadTest(unittest.TestCase):
    """这份标准件在**我们的读侧**成立：sha256、记录数、段、相机段、非规范块、非法名。"""

    @classmethod
    def setUpClass(cls):
        # ★ 没有 skip 这条路 ★ 动作不在本机 ⇒ 本类整体报错，话里带两条链接与全部候选。
        cls.motion = gt.require_lamb()
        cls.structure = read_vmd_structure(cls.motion)
        cls.document = inspect_json(cls.motion)
        cls.info = cls.document["models"][0]["motion"]
        cls.warning_codes = [warning["code"] for warning in cls.document.get("warnings", [])]
        print("[t50] lamb = %s" % cls.motion)
        print("[t50] 记录数（我们的读取器）：" + motion_summary(cls.info))
        print("[t50] 段（独立字节走查）：有记录的 %s；声明为空的 %s；★ 缺的段计数 %s ★；"
              "非规范插值块 %d；非法名字段 %d；末尾余 %d 字节"
              % (cls.structure["sections_with_records"], cls.structure["sections_declared_empty"],
                 cls.structure["sections_missing"],
                 cls.structure["noncanonical_interpolation_blocks"],
                 cls.structure["illegal_name_fields"], cls.structure["bytes_left"]))

    def test_the_file_is_the_recorded_one(self):
        """★ sha256 记账 ★ 换一份文件（哪怕是同一个动作的短骨变体）⇒ 这一条必须红。"""
        self.assertEqual(self.structure["bytes"], LAMB_LONG_BYTES,
                         "这份 lamb 的字节数不是记账的那一份：%s" % self.motion)
        self.assertEqual(self.structure["sha256"], LAMB_LONG_SHA256,
                         "这份 lamb 不是用例记账的那一份（换一份文件必须红）：要 %s，拿到 %s（%s）"
                         % (LAMB_LONG_SHA256, self.structure["sha256"], self.motion))
        self.assertEqual(sha256_of(self.motion), LAMB_LONG_SHA256, "上面那份 sha256 复核不一致")

    def test_the_reader_reports_the_recorded_record_counts(self):
        for label, got, want in (("bone_keyframe_count", self.info["bone_keyframe_count"], LAMB_LONG_BONE_KEYS),
                                 ("bone_track_count", self.info["bone_track_count"], LAMB_LONG_BONE_TRACKS),
                                 ("morph_keyframe_count", self.info["morph_keyframe_count"], LAMB_LONG_MORPH_KEYS),
                                 ("morph_track_count", self.info["morph_track_count"], LAMB_LONG_MORPH_TRACKS),
                                 ("camera_keyframe_count", self.info["camera_keyframe_count"], LAMB_LONG_CAMERA_KEYS),
                                 ("ik_track_count", self.info["ik_track_count"], LAMB_LONG_IK_KEYS),
                                 ("max_frame", self.info["max_frame"], LAMB_LONG_MAX_FRAME)):
            self.assertEqual(got, want, "%s 对不上：%s" % (label, motion_summary(self.info)))
        self.assertEqual(self.info["preferred_fps"], LAMB_LONG_FPS)
        self.assertEqual(self.info["target_model_name"], LAMB_LONG_TARGET_MODEL)
        self.assertEqual([track["bone_name"] for track in self.info["bone_tracks"]][:1], ["センター"],
                         "第一条骨轨的名字不是实测的那一个")
        # 与独立字节走查逐条对账（两份实现不一致 = 最该被看见的那条信息）。
        self.assertEqual(self.structure["section_counts"]["bone"], self.info["bone_keyframe_count"],
                         "字节走查与我们的读取器对骨键条数不一致")
        self.assertEqual(self.structure["section_counts"]["morph"], self.info["morph_keyframe_count"],
                         "字节走查与我们的读取器对形态键条数不一致")
        self.assertEqual(self.structure["section_counts"]["camera"], self.info["camera_keyframe_count"])
        self.assertEqual(self.structure["bone_frames"], (0, LAMB_LONG_MAX_FRAME))

    def test_the_camera_section_is_absent(self):
        """相机段：**没有**（0 条键，而且模型侧的相机轨也是空）。"""
        self.assertEqual(self.info["camera_keyframe_count"], 0)
        self.assertEqual(self.info["camera_keyframes"], [])
        self.assertEqual(self.structure["section_counts"]["camera"], 0,
                         "字节走查说相机段有记录，而读取器说 0 条")
        self.assertNotIn("vmd.camera_only", self.warning_codes,
                         "这不是一份相机专用的动作：%r" % (self.warning_codes,))

    def test_the_sections_this_file_carries_and_the_one_it_is_missing(self):
        """段数：**有记录的只有骨与形态**；相机/灯光/自阴影三段的计数在、值都是 0；★ 表示枠段的
        计数**整个不在**（文件比规范短 4 字节）★ —— 严格的文件级读侧会在那里停下来。"""
        self.assertEqual(self.structure["sections_with_records"], ["bone", "morph"])
        self.assertEqual(self.structure["sections_declared_empty"], ["camera", "light", "self_shadow"])
        self.assertEqual(self.structure["sections_missing"], ["ik"],
                         "实测：这份文件少了表示枠（IK）段的计数 —— %r" % (self.structure,))
        self.assertEqual(self.structure["consumed"], LAMB_LONG_BYTES,
                         "字节走查的终点不是记账的那一份 lamb（换了一份文件？）：%r" % (self.structure,))
        self.assertEqual(self.structure["bytes_left"], 0)
        # 产品自己的说法（文件级读侧的唯一入口）：它读不完这份文件，并说清停在哪。
        done = run_io_selftest(self.motion, "long")
        text = (done.stdout or "") + (done.stderr or "")
        self.assertIn("[FAIL] " + os.path.basename(self.motion) + ": read_vmd_file", text,
                      "文件级读侧应当如实报出它读不完这份文件：\n" + text[-3000:])
        self.assertIn("the file ends inside a 32 bit field", text,
                      "红的话里必须说清「文件在某处断了」：\n" + text[-3000:])
        self.assertIn("offset %d" % LAMB_LONG_BYTES, text,
                      "断点就是文件末尾（= 缺的那个段计数）：\n" + text[-3000:])
        self.assertIn("4 bytes needed, 0 left", text)

    def test_the_file_level_round_trip_refuses_and_names_the_missing_four_bytes(self):
        """读写往返的承诺不该被无声地打折：产品读得动它（nanoem 那一路），但重编码会比源文件**多 4 字节**
        —— 那正是缺掉的段计数。"""
        out = tmp_path("delete-key-out.vmd")
        done = run_mmdm("motion_delete_key", "--model", MODEL, "--motion", self.motion,
                        "--bone", "センター", "--frame", "0", "--output", out)
        text = (done.stdout or "") + (done.stderr or "")
        self.assertNotEqual(done.returncode, 0, "这份动作不该被无声地重编码（改了字节就该拒绝）：\n" + text)
        self.assertIn("source_not_reproducible", text, text)
        self.assertIn(str(LAMB_LONG_BYTES), text, "话里要有源文件的字节数：\n" + text)
        self.assertIn(str(LAMB_LONG_BYTES + 4), text, "重编码多出的 4 字节就是缺掉的段计数：\n" + text)
        self.assertFalse(os.path.isfile(out), "拒绝的跑不许留下半成品：%s" % out)

    def test_no_illegal_names_and_the_recorded_block_shape(self):
        """非法名：0 条（读取器与字节走查两边都对得上）。非规范插值块：**每一条**（15037/15037）。"""
        self.assertEqual(self.structure["illegal_name_fields"], LAMB_LONG_ILLEGAL_NAMES,
                         "非法名字段条数不是实测值：%r" % (self.structure,))
        for code in self.warning_codes:
            self.assertNotIn("cp932", code, "出现了名字段解码的告警：%r" % (self.warning_codes,))
        # 正控：镜像判据在我们**自己写侧产出**的入库 fixture 上必须判「规范」（否则它成了「永远说不同」）。
        self.assertTrue(os.path.isfile(FIXTURE_MOTION), FIXTURE_MOTION)
        blocks = first_bone_blocks(FIXTURE_MOTION, 2)
        self.assertEqual(len(blocks), 2, "入库 fixture 的骨键条数变了：%s" % FIXTURE_MOTION)
        for block in blocks:
            self.assertEqual(canonical_interpolation_block(block), block,
                             "我们自己的写侧产出的插值块必须判等（%s）—— 镜像判据失效了" % FIXTURE_MOTION)
        # 实测：这份动作的**每一条**骨键都与规范块不同（于是读侧为每一条保留原字节）。
        self.assertEqual(self.structure["noncanonical_interpolation_blocks"], LAMB_LONG_NONCANONICAL_BLOCKS,
                         "非规范插值块条数不是实测值：%r" % (self.structure,))
        self.assertEqual(self.structure["noncanonical_interpolation_blocks"], self.info["bone_keyframe_count"],
                         "非规范块应当是**每一条**骨键（实测），对不上说明读侧/镜像分叉了")

    def test_the_short_variant_is_a_different_file_and_is_not_the_standard_piece(self):
        """★ (c) ★ 旁边那份「足ボーン短い人用」是**另一个变体，不是本票的标准件**：只报结构事实。

        会失败的路：它在本机、字节/sha/结构却与记账不符 ⇒ 红。本机没有它时**打印**一句（不是 skip）。
        """
        sibling = os.path.join(os.path.dirname(self.motion), gt.LAMB_SHORT_VARIANT_NAME)
        if not os.path.isfile(sibling):
            print("[t50] [INFO] 旁边没有 %s（另一个变体，不是标准件；本机没有它只报这一句）"
                  % gt.LAMB_SHORT_VARIANT_NAME)
            return
        short = read_vmd_structure(sibling)
        print("[t50] 短骨变体 %s：%d 字节、骨 %d 帧键 / 形态 %d、相机 %d、缺的段计数 %s、"
              "非规范插值块 %d、非法名 %d"
              % (gt.LAMB_SHORT_VARIANT_NAME, short["bytes"], short["section_counts"]["bone"],
                 short["section_counts"]["morph"], short["section_counts"]["camera"],
                 short["sections_missing"], short["noncanonical_interpolation_blocks"],
                 short["illegal_name_fields"]))
        self.assertEqual(short["bytes"], LAMB_SHORT_BYTES, "短骨变体的字节数不是实测值")
        self.assertEqual(short["sha256"], LAMB_SHORT_SHA256, "短骨变体的 sha256 不是实测值")
        self.assertNotEqual(short["sha256"], LAMB_LONG_SHA256,
                            "短骨变体与标准件必须是两份**不同**的文件（否则它就不是「另一个变体」）")
        self.assertEqual(short["section_counts"]["bone"], LAMB_SHORT_BONE_KEYS)
        self.assertEqual(short["bytes"] - LAMB_LONG_BYTES, BONE_STRIDE,
                         "实测：两个变体只差一条骨键（111 字节）")
        self.assertEqual(short["sections_missing"], ["ik"], "短骨变体同样缺表示枠段的计数")


if __name__ == "__main__":
    unittest.main(verbosity=2)
