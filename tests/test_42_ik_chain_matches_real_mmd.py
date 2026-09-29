#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 42 的收尾判据：**求值器的模型自带 IK 与真 MMD 在 `single-leg-ik` 的腿链上同答**。

### 为什么要有这一条（票 42 测量轮的发现）

`assets/oracle/single-leg-ik/**` 是**真 MMD**（v9.32 x64 + MMDBridge 1.2.4）采下来的腿链真值，
已经在仓库里；而 `tests/test_04_eval.py::test_single_leg_ik_excludes_the_ik_chain` **刻意把那 4 根链节骨排除掉**
（理由：saba 的 IK 解算细节与 MMD 不同 —— 那条比的是 saba，不是 MMD）。
于是仓库里一直存在一份**没有守卫的真值对齐**：我们在这份资产上其实与 MMD 对得上，但**没有任何用例钉着它** ——
谁把 IK 改坏都不会红。本文件把那条对齐钉住（**只加用例：不动实现、不动既有用例**）。

### 两个生产者

* **A（独立生产者）**：真 MMD 采集 `assets/oracle/single-leg-ik/oracle.jsonl` ——
  `{"frame","bone","idx","m"}`，`m` = MMD 左手系的**行主序**世界矩阵、**平移在 3/7/11**
  （采集侧已把 MMDBridge 的 D3DMATRIX 转置过来，见 docs/mmd-oracle-refresh.md §2；
  与 `mmdm dump_bones --format json` **同一 schema**）。
* **B（被测）**：`mmdm dump_bones --model assets/fixtures/single-leg-ik.pmx --motion <同一份 vmd>`。

### 口径（每条都有理由，别拆开看）

1. **窗口只有帧 15..29**。本份动作的 IK 轨是 `{帧 0: off, 帧 15: on, 帧 30: off}`（`mmdm inspect` 实测），
   而**真 MMD 在这份上整段都开着 IK**（下面 `test_mmd_itself_reaches_in_the_window` 就是这条证据：
   MMD 的 |左足首 − 左足ＩＫ| 在窗口里 <= 1.223e-04 ⇒ 目标真的被够到了 ⇒ IK 只能开着）。
   归因见本仓的记账：`src/fixtures/fixture_specs.cpp:878-887`「相机段非空 ⇒ 真 MMD **读不到**它之后的段」；
   本份的相机段**确实非空**（`mmdm camera_dump` 实测 **3 键**，帧 0/15/30）。
   ⇒ 帧 0..14 与帧 30 上两边**必然**不同（真 MMD 解算、我们照读 off 记录），那一段**不许**当 IK 结论读；
   `KnownPollutedWindowTest` 把这件事和「这条判据有牙」一起钉住。
2. **真资产缺了是红不是 skip**：本文件读的是**入库**的 `assets/oracle/single-leg-ik/**`（git 跟踪）。
   它不在 = 仓库坏了 ⇒ `AssertionError`。本机的工作副本 `.dsh/ground/oracle/single-leg-ik/**`
   在 2026-09-29 实测与入库副本**逐字节相同**（oracle.jsonl sha256 `885dedc5…`、provenance.json `532adcb3…`），
   但判据只依赖入库的那一份（干净克隆不需要 `.dsh` 就能跑）。
3. `provenance.json` 是 `mmdm.oracle.provenance/1` ⇒ **没有 `switches` 块** ⇒ `ik_tracks` 是 **UNKNOWN**
   （**没记**，不是 "on"）。所以「MMD 这次跑的时候腿 IK 全开」这句话**不是从记账里读出来的**，
   而是**从数据本身**证出来的（见口径 1）。`CaptureIntegrityTest` 把「它是 UNKNOWN」也钉住 ——
   免得有人把 UNKNOWN 读成 True。

### ★ 共享前提（谁要拿这条判据外推，先读这段）★

我们与 **saba** 共享一个已知偏差：**VMD 的 64 字节插值块按转置读法**（只读前 16 字节、stride 1 取列
⇒ 平移 Z 与旋转 x1 永远读成填充字节；nanoem 同错），而**真 MMD 不共享**
（`tools/saba_harness/README.md:130-132`；ADR-0011 的补记 2 把它记成「将来任何『我们 vs 真 MMD』
结论的前置声明」）。⇒ 本文件里任何「我们 == 真 MMD」的话都**只在这条前提之上**成立。

**它在这一份动作上没有牙**（本文件自己量的）：锚骨 `全ての親` 与链根 `左足` 在窗口里与 MMD
**逐位相同**（|Δ| = 0.000000000），目标骨 `左足ＩＫ` <= 4.468e-05 —— 也就是说这个动作上
**插值采样本身**是一致的，残差不是插值读法来的。**换一份动作就不一定。**

### 实测（2026-09-29，基线 `9c455c0`，本树 build/mmdm.exe）

帧 15..29（15 帧 × 6 骨），|Δ| = 我们的世界位置 − MMD 的世界位置：

| 骨 | 最差 |Δpos| | 在哪一帧 |
|---|---|---|
| `全ての親` | 0.000000000 | —（逐位相同） |
| `左足` | 0.000000000 | —（逐位相同） |
| `左ひざ` | **0.004127201** | f15 |
| `左足首` | 0.000207411 | f22 |
| `左つま先` | 0.001508556 | f24 |
| `左足ＩＫ` | 0.000044677 | f24 |

* 膝的内角（`左足–左ひざ–左足首`）：两边最差差 **0.028488°**（f27）；MMD 从 149.6097°（f15）走到 108.9641°（f29）。
* 目标到达 `|左足首 − 左足ＩＫ|`：**MMD 最差 1.223e-04（f22）、我们最差 1.708e-04（f24）**，两边 |差| 最差 **9.2253e-05**（f23）。
* `左ひざ` 那 4.1e-3 是**整条腿所在平面**（2 链节 CCD 的一个自由度）上的差，**不是**「没够到」：
  同一个窗口里踝到目标的差两边都 <= 1.7e-4。把它绕 hip→ankle 轴转回 MMD 那一侧，
  膝点残差从 4.13e-3 降到 ≈ 9.3e-5（f15）… 5.1e-4（f29）⇒ 主体是那个自由度上的差，但不是纯的。
* 参考：本仓记的**跨软件地板**是 **0.0036~0.0041 单位 / 0.680~0.733°**（票 19，量在**别的资产**的**形变**上）。
  ★ 本文件**不**拿它当这一帧的界（票 42 就是因为它不覆盖这一帧才开的）★ —— 这里只用作**量级参照**。

### 反证（先红 → 还原 + touch → 重建 → 绿；原始输出见票 42 的收尾报告）

* **CP1 拿掉单轴限位投影**（`src/eval/skeleton_evaluator.cpp` 的 `solve_link` 里
  `if (!limit.has_angle_limit) return;` 直接早退）⇒ 链节姿态大变 ⇒ 本文件红。
* **CP2 抬高「已经对准」的阈值**（`kAngleEpsilon` 1e-6 → 1e-2）⇒ 收敛的最后几步被跳过 ⇒ 本文件红。
* 两条都**还原**（`git checkout` + `touch` + 重建）之后转绿。
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import oracle_common as oc  # noqa: E402  —— oracle 定位/记账的唯一实现

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "single-leg-ik.pmx")
MOTION = os.path.join(FIXTURES, "single-leg-ik.vmd")
SAMPLE = os.path.join(oc.oracle_dir(), "single-leg-ik")
ORACLE_JSONL = os.path.join(SAMPLE, "oracle.jsonl")
PROVENANCE = os.path.join(SAMPLE, "provenance.json")
TMP = os.path.join(ROOT, "build", "test-tmp", "t42-ik-oracle-guard")

LAST_FRAME = 30
#: 两边都开着 IK 的那一段（见模块 docstring 的口径 1）。**判据只钉这里。**
IK_WINDOW = tuple(range(15, 30))
#: 真 MMD 解算、我们照读 off 记录的那一段 + 帧 30。**不许**当 IK 结论读（只用来证明判据有牙）。
POLLUTED_WINDOW = tuple(range(0, 15)) + (30,)

IK_BONE = u"左足ＩＫ"
HIP, KNEE, ANKLE = u"左足", u"左ひざ", u"左足首"
ANCHOR_BONES = (u"全ての親", u"左足")
CHAIN_BONES = (u"左足", u"左ひざ", u"左足首", u"左つま先")
ALL_BONES = (u"全ての親", u"左足", u"左ひざ", u"左足首", u"左つま先", u"左足ＩＫ")

# ---- 容差：每一条都是「实测 + 余量」，实测值写在注释里（不是拍脑袋的常数）----
# 膝内角（度）：实测最差 0.028488（f27）⇒ 1.75x。
KNEE_ANGLE_BOUND_DEG = 0.05
# 目标到达：**两边各自**都要 <= 这条。实测 MMD 最差 1.223e-04（f22）/ 我们最差 1.708e-04（f24）。
REACH_BOUND = 2.0e-04
# 目标到达的**两边之差**。实测最差 9.2253e-05（f23）⇒ 1.6x。
REACH_AGREEMENT_BOUND = 1.5e-04
# 锚骨（全ての親 / 左足）：实测 0.000000000（逐位相同）；这条线只是把它写成「不许有差」。
ANCHOR_BOUND = 1.0e-06
# 链节世界位置（4 根骨里最差的那一根）。实测 4.127201e-03（f15 左ひざ，整腿平面的那个自由度）。
CHAIN_POS_BOUND = 6.0e-03
# 判别力下限：污染窗口上这个度量必须**大**。实测 0.876862（f3 左つま先）⇒ 8.8x 的余量。
TEETH_BOUND = 0.1


# --------------------------------------------------------------------------------------
# 两个生产者共用的读数/几何
# --------------------------------------------------------------------------------------

def load_rows(path, label):
    """读一份 `{frame,bone,idx,m}` 的 JSONL -> `{frame: {bone: [16 个 float]}}`。

    **空文件 / 缺文件 / 坏行一律抛 AssertionError（红），不返回空字典** ——
    空收集会让「逐样本比」变成「一个样本都没比」的绿（本仓反复踩过的形态）。
    """
    if not os.path.isfile(path):
        raise AssertionError(
            "%s 不在：%s（入库的 oracle 采集；缺了 = 仓库坏了，**不是**「本机没有真值」。"
            "补：git checkout -- %s）" % (label, path, os.path.relpath(SAMPLE, ROOT)))
    rows = {}
    samples = 0
    with open(path, "r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError as exc:
                raise AssertionError("%s 第 %d 行不是合法 JSON：%s" % (path, number, exc))
            matrix = record.get("m")
            if not isinstance(matrix, list) or len(matrix) != 16:
                raise AssertionError("%s 第 %d 行的 m 不是 16 个数：%r" % (path, number, matrix))
            rows.setdefault(record["frame"], {})[record["bone"]] = matrix
            samples += 1
    if samples == 0:
        raise AssertionError("%s 一行样本都没有 —— 判据会**空转**（空文件不是「没有真值」，是坏了）" % path)
    return rows


def position(matrix):
    return (matrix[3], matrix[7], matrix[11])


def delta(a, b):
    return tuple(x - y for x, y in zip(a, b))


def norm(vector):
    return math.sqrt(sum(x * x for x in vector))


def distance(a, b):
    return norm(delta(a, b))


def knee_angle_deg(pose):
    """`左足–左ひざ–左足首` 的内角（度）。0 = 完全伸直，180 = 完全折起。"""
    thigh = delta(position(pose[KNEE]), position(pose[HIP]))
    shin = delta(position(pose[ANKLE]), position(pose[KNEE]))
    cosine = sum(x * y for x, y in zip(thigh, shin)) / (norm(thigh) * norm(shin))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def reach(pose):
    """目标到达：`|左足首 − 左足ＩＫ|`。"""
    return distance(position(pose[ANKLE]), position(pose[IK_BONE]))


class MmdmTestCase(unittest.TestCase):
    """共同前置：二进制在（缺了 skip + 说明怎么补）；样机与入库的 oracle 在（**缺了红**）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(MMDM):
            raise unittest.SkipTest(
                "mmdm.exe 不在：%s（补：cmd //c \"tools\\build.bat\"）" % MMDM)
        for path in (MODEL, MOTION):
            if not os.path.isfile(path):
                raise AssertionError(
                    "入库的样机不在：%s —— 它不是「本机资产」，是仓库里的 fixtures；"
                    "缺了是**红**，不是 skip（补：git checkout -- assets/fixtures）" % path)
        cls.oracle = load_rows(ORACLE_JSONL, u"真 MMD 采集")
        cls.ours = cls.dump_ours()

    @classmethod
    def dump_ours(cls):
        """生产者 B：跑一次 CLI，**原始输出落盘**（报告里引的就是它）。"""
        if not os.path.isdir(TMP):
            os.makedirs(TMP)
        output = os.path.join(TMP, "ours.json")
        args = [MMDM, "dump_bones", "--model", MODEL, "--motion", MOTION,
                "--start", "0", "--end", str(LAST_FRAME), "--output", output, "--format", "json"]
        env = dict(os.environ)
        qt_bin = os.path.join(ROOT, ".dsh", "qt", "6.11.2", "msvc2022_64", "bin")
        if os.path.isdir(qt_bin):
            env["PATH"] = qt_bin + os.pathsep + env.get("PATH", "")
        proc = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=600)
        with open(os.path.join(TMP, "dump_bones.log"), "w", encoding="utf-8", newline="") as handle:
            handle.write(" ".join(args) + "\n" + proc.stdout + proc.stderr)
        if proc.returncode != 0:
            raise AssertionError("dump_bones 退出码 %d（原始输出：%s/dump_bones.log）"
                                 % (proc.returncode, TMP))
        return load_rows(output, u"我们的求值")

    def both(self, frame):
        """两端都必须在（缺一帧就是**红**：判据不许在「少了几帧」时静默变窄）。"""
        for side, rows in ((u"真 MMD 采集", self.oracle), (u"我们的求值", self.ours)):
            if frame not in rows:
                raise AssertionError("%s 里没有帧 %d（这份判据本来就要它；缺帧不是「跳过这一帧」）"
                                     % (side, frame))
            missing = [bone for bone in ALL_BONES if bone not in rows[frame]]
            if missing:
                raise AssertionError("%s 的帧 %d 里缺骨 %s（骨名按 PMX 原名匹配；缺了说明采的不是这份资产）"
                                     % (side, frame, missing))
        return self.oracle[frame], self.ours[frame]


class CaptureIntegrityTest(unittest.TestCase):
    """真值侧的门槛：这份采集**是关于哪份字节的**、以及它的开关记账到底是「记了」还是「没记」。"""

    def test_the_capture_pins_the_very_bytes_we_feed_the_evaluator(self):
        """provenance 里的 pmx/vmd sha256 必须命中**我们喂给求值器的那两份**（口径的根）。

        `.dsh/ground/oracle/single-leg-ik/**` 与本文件读的 `assets/oracle/single-leg-ik/**`
        是同一份字节（2026-09-29 实测 sha256 相同），所以两边指的是同一份现场。
        """
        for path in (PROVENANCE, ORACLE_JSONL):
            if not os.path.isfile(path):
                raise AssertionError("入库的 oracle 记账/样本不在：%s（缺了 = 红，不是 skip）" % path)
        provenance = oc.load_json(PROVENANCE)
        problems = oc.check_provenance_pins(provenance, fixtures_root=FIXTURES,
                                            source=os.path.relpath(PROVENANCE, ROOT))
        self.assertEqual(problems, [], "provenance 的输入记账不命中：%s" % problems)
        problems = oc.check_provenance_schema(provenance, source=os.path.relpath(PROVENANCE, ROOT))
        self.assertEqual(problems, [], "provenance 的形状不认识：%s" % problems)
        pinned = {os.path.basename(str(path).replace("\\", "/"))
                  for _k, path, _s in oc.provenance_pins(provenance)}
        self.assertEqual(pinned, {"single-leg-ik.pmx", "single-leg-ik.vmd"},
                         "这份采集钉的不是腿链样机的那两份字节：%s" % sorted(pinned))

    def test_the_ik_switch_is_recorded_as_unknown_not_as_on(self):
        """`ik_tracks` 在这份采集里是 **UNKNOWN**（/1 没有 switches 块 ⇒ **没记**），不是 True。

        ⇒ 「MMD 当时腿 IK 全开」这句话只能**从数据本身**证（IkWindowTest 的第一条），
           不许有人把 UNKNOWN 读成「开着」，也不许有人拿它当「关着」。
        """
        provenance = oc.load_json(PROVENANCE)
        self.assertEqual(oc.provenance_schema(provenance), oc.PROVENANCE_SCHEMA_V1,
                         "这份是 /1 的历史记账；它一旦升版，这条判据与下面的 UNKNOWN 断言都要重看")
        switches = oc.provenance_switches(provenance)
        self.assertIs(switches["ik_tracks"], oc.UNKNOWN,
                      "ik_tracks 必须是 UNKNOWN（没记）；拿到 %r 说明读侧把缺席当成了值"
                      % (switches["ik_tracks"],))


class IkWindowTest(MmdmTestCase):
    """★ 本票的主判据 ★：帧 15..29 上，我们与真 MMD 的腿链同答。"""

    def test_mmd_itself_reaches_in_the_window(self):
        """口径 1 的证据：**真 MMD** 在窗口里够得到目标 ⇒ 它那时候的腿 IK 是**开着**的。

        实测最大 1.223e-04（f22）。这条同时是下面所有「我们 == MMD」断言的前提检查：
        如果 MMD 那一段其实没解算（IK 关着），它的踝就会停在静置位置、|踝 − IK 骨| ≈ 0.67 ⇒ 这条先红。
        """
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            oracle, _ours = self.both(frame)
            value = reach(oracle)
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(
            worst, REACH_BOUND,
            u"真 MMD 在窗口里没够到目标（最差 %.9g @f%s > %.3g）—— 那它就不是「目标真的被解算过」的那一段，"
            u"下面所有对齐断言的前提都没了" % (worst, worst_frame, REACH_BOUND))
        print("T42 oracle reach: MMD worst |left ankle - left foot IK| = %.9g @f%s" % (worst, worst_frame))

    def test_our_evaluator_reaches_in_the_window(self):
        """我们这边也要够到：实测最差 1.708e-04（f24）。"""
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            _oracle, ours = self.both(frame)
            value = reach(ours)
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(worst, REACH_BOUND,
                             u"我们在窗口里没够到目标（最差 %.9g @f%s > %.3g）"
                             % (worst, worst_frame, REACH_BOUND))
        print("T42 ours reach: ours worst |left ankle - left foot IK| = %.9g @f%s" % (worst, worst_frame))

    def test_reaching_agrees_with_the_capture(self):
        """目标到达的**两边之差**（不是单向 <=）：实测最差 9.2253e-05（f23）。"""
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            value = abs(reach(oracle) - reach(ours))
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(worst, REACH_AGREEMENT_BOUND,
                             u"目标到达两边不一致（最差 %.9g @f%s > %.3g）"
                             % (worst, worst_frame, REACH_AGREEMENT_BOUND))
        print("T42 reach agreement: worst |MMD - ours| = %.9g @f%s" % (worst, worst_frame))

    def test_knee_angle_matches_the_capture(self):
        """膝的内角（链节「弯了多少」）：实测最差 0.028488 度（f27）。"""
        worst = 0.0
        worst_frame = None
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            value = abs(knee_angle_deg(oracle) - knee_angle_deg(ours))
            if value > worst:
                worst, worst_frame = value, frame
        self.assertLessEqual(worst, KNEE_ANGLE_BOUND_DEG,
                             u"膝内角与真 MMD 不一致（最差 %.6f 度 @f%s > %.3g 度）"
                             % (worst, worst_frame, KNEE_ANGLE_BOUND_DEG))
        print("T42 knee: worst |dangle| = %.6f deg @f%s (MMD %.4f -> %.4f)"
              % (worst, worst_frame, knee_angle_deg(self.oracle[IK_WINDOW[0]]),
                 knee_angle_deg(self.oracle[IK_WINDOW[-1]])))

    def test_anchor_bones_are_identical(self):
        """锚骨（`全ての親`/`左足`）逐位相同：实测 0.000000000。

        这条是**共享前提的化验单**（见模块 docstring）：这两个骨的平移/旋转是**插值采样**出来的，
        它们逐位相同 ⇒ 这一份动作上「我们与 saba 共享的转置读法」**没有**污染这条判据。
        """
        worst = 0.0
        worst_at = None
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            for bone in ANCHOR_BONES:
                value = distance(position(oracle[bone]), position(ours[bone]))
                if value > worst:
                    worst, worst_at = value, (frame, bone)
        self.assertLessEqual(worst, ANCHOR_BOUND,
                             u"锚骨与真 MMD 不一致（最差 %.9g @%s > %.3g）：锚骨差说明**不是** IK 的问题，"
                             u"而是喂进去的东西（插值采样/静置数据）就先差了"
                             % (worst, worst_at, ANCHOR_BOUND))
        print("T42 anchors: worst |dpos| = %.9g @%s (0 = bit-identical)" % (worst, worst_at))

    def test_chain_poses_are_within_the_measured_bound(self):
        """链节世界位置：实测最差 4.127201e-03（f15 `左ひざ`，整腿所在平面那个自由度）。

        逐骨实测（帧 15..29）：`左ひざ` 4.127201e-03 / `左つま先` 1.508556e-03 /
        `左足首` 2.07411e-04 / `左足` 0.000000000 —— 都打印出来，红了才知道是**哪根骨**。
        """
        worst = 0.0
        worst_at = None
        per_bone = {}
        for frame in IK_WINDOW:
            oracle, ours = self.both(frame)
            for bone in CHAIN_BONES:
                value = distance(position(oracle[bone]), position(ours[bone]))
                per_bone[bone] = max(per_bone.get(bone, 0.0), value)
                if value > worst:
                    worst, worst_at = value, (frame, bone)
        print("T42 chain: worst |dpos| = %.9g @%s | per bone %s"
              % (worst, worst_at, ", ".join("%s %.9g" % (b, per_bone[b]) for b in CHAIN_BONES)))
        self.assertLessEqual(worst, CHAIN_POS_BOUND,
                             u"链节世界位置与真 MMD 差太多（最差 %.9g @%s > %.3g）"
                             % (worst, worst_at, CHAIN_POS_BOUND))


class KnownPollutedWindowTest(MmdmTestCase):
    """帧 0..14 与 30 上两边**必然**不同（真 MMD 解算 / 我们照读 off 记录）—— 这条测「判据有牙」。

    ★ 它不是「MMD 的 IK 结论」，**不许**拿这一段说任何一边对错 ★；它的作用有两个：
    ① 证明同一个资产上这条度量**看得见**差别（否则「窗口里 <= 6e-3」可能只是因为它什么都看不见）；
    ② 把这份已知污染钉在用例里，好让将来真去修「MMD 读不到相机段之后的段」这件事的人**先看到它**。
    """

    def test_the_polluted_window_is_visibly_different(self):
        worst = 0.0
        worst_at = None
        for frame in POLLUTED_WINDOW:
            oracle, ours = self.both(frame)
            for bone in CHAIN_BONES:
                value = distance(position(oracle[bone]), position(ours[bone]))
                if value > worst:
                    worst, worst_at = value, (frame, bone)
        self.assertGreater(
            worst, TEETH_BOUND,
            u"污染窗口上两边**应该**差得远（这条度量要能看见差别），实测只有 %.9g @%s <= %.3g —— "
            u"那 IK 窗口里那条「对齐」就可能是空的（度量本身没有牙）"
            % (worst, worst_at, TEETH_BOUND))
        oracle, ours = self.both(0)
        self.assertGreater(abs(knee_angle_deg(oracle) - knee_angle_deg(ours)), 90.0,
                           u"帧 0：真 MMD 把腿折到目标上（内角 %.3f 度），我们照读帧 0 的 IK off（内角 %.3f 度）"
                           u"—— 这条差正是「相机段非空 ⇒ MMD 读不到其后的 IK 段」那笔账"
                           % (knee_angle_deg(oracle), knee_angle_deg(ours)))
        print("T42 teeth: polluted window worst |dpos| = %.9g @%s (IK window bound is %.3g)"
              % (worst, worst_at, CHAIN_POS_BOUND))


class OracleLoaderIsNotVacuousTest(unittest.TestCase):
    """读者自己的反证：空文件 / 坏行 / 不是 16 个数 **必须**按名字红，不许静默变空。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="t42-oracle-")

    def tearDown(self):
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def write(self, text):
        path = os.path.join(self.tmp, "oracle.jsonl")
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        return path

    def test_a_missing_capture_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(os.path.join(self.tmp, "nope.jsonl"), u"真 MMD 采集")
        self.assertIn(u"不是", str(caught.exception))

    def test_an_empty_capture_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(self.write(""), u"真 MMD 采集")
        self.assertIn(u"空转", str(caught.exception))

    def test_a_short_matrix_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(self.write('{"frame":0,"bone":"x","idx":0,"m":[1,2,3]}\n'), u"真 MMD 采集")
        self.assertIn(u"16 个数", str(caught.exception))

    def test_a_broken_line_is_red_by_name(self):
        with self.assertRaises(AssertionError) as caught:
            load_rows(self.write("not json\n"), u"真 MMD 采集")
        self.assertIn(u"不是合法 JSON", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
