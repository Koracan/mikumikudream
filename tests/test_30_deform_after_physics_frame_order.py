# -*- coding: utf-8 -*-
"""票 30：`deform_after_physics`（PMX 0x1000）的骨在**物理之前**那一遍也必须拿到自己的动画姿态。

为什么要有这个模块（票 30 的发现）：修好之后，`eval_probe` 那条
「mode-1/2 results reach the evaluation in the same frame」**只在起始帧**上看得见这个 bug ——
帧 >= 1 时它比较的两边（求值输出 / 物理报告）读的是**同一个**姿态通道，通道一起错、它就一起绿。
票面的窗口实验（`--start f --frames 1`，单帧窗口 = 该帧自己的差）给出 sqrt((0.04f)^2 + 1.16)，
f=0 -> 1.07703296、f=1 -> 1.07777549、f=3 -> 1.08369738 —— 恰好 = |本骨的动画世界位置 − 父骨世界位置|。
所以那条自检需要本模块补上**产品侧**的判据：直接钉求值输出里 0x1000 那根骨的**世界位置**。

判据的来源（**全部来自资产本身**，不来自被测二进制的中间量）：
  * `src/fixtures/fixture_specs.cpp::make_deform_after_physics()` 与 `assets/fixtures/README.md` 声明：
      - bone[1] '物理親あり'：parent 0，静置原点 (0, 1.0, -0.4)，**开** 0x1000，带**模式 2** 刚体 剛体あり；
      - bone[3] '物理親なし'：parent 0，静置原点 (0, 1.0, +0.4)，**不**开 0x1000，刚体参数与前者逐字段相同；
      - 动作给这两根父骨逐帧 +0.04 X（`make_dense_translation_motion(..., 30, 0.04f, 0, 0)`）：
        帧 f 的姿态位置 = (0.04f, 1.0, ∓0.4)；
      - 两根骨唯一的差别就是 0x1000 这一个位（`deform-after-physics` 样机就是为此造的）。
  * 模式 2 = 物理演算 + ボーン位置合わせ：**位置**取骨骼自己的动画姿态、**旋转**取物理
    （saba 的 `DynamicAndBoneMergeMotionState::ReflectGlobalTransform()`：`btGlobal[3] = global[3]`）。
    => 两根父骨的**世界位置**都必须等于「静置原点 + 动画平移」，逐帧、逐根，只有 z 的符号不同。

★ 反证（这条守卫会失败吗）★ 见票面 `.scratch/gui-motion-editing/issues/30-*.md`：把
`Runtime::evaluate_pass()` 的第一遍改回「跳过 0x1000 的骨」（= 只有 `after_physics_pass` 那一遍算它们），
重建后本模块红（flagged 骨在帧 0..4 全被钉在父骨位置 (0,0,0)），改回来 + `touch` + 重建则绿。
三次原始输出（先红 -> 还原 -> 绿）在票面里。
"""
import json
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "deform-after-physics.pmx")
MOTION = os.path.join(FIXTURES, "deform-after-physics.vmd")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")

FRAMES = 5
# 下标来自 fixture_specs.cpp 的 m.bones.push_back(...) 顺序（README 里的 '物理親あり' / '物理親なし'）。
FLAGGED = 1        # 物理親あり（0x1000）
PLAIN = 3          # 物理親なし（对照：除标记位与 z 的符号外逐字段相同）
REST_FLAGGED = (0.0, 1.0, -0.4)
REST_PLAIN = (0.0, 1.0, 0.4)
STEP_X = 0.04      # 每帧 +0.04 X（资产的 VMD 声明）
TOL = 1.0e-6


def animated_position(frame, rest):
    """资产声明的期望值：静置原点 + 动画平移（帧 f -> 静置 + 0.04f X）。**不由被测二进制造出来**。"""
    return (rest[0] + STEP_X * frame, rest[1], rest[2])


def translation_of(matrix):
    """行主序 4x4 的平移分量（dump_frames 的骨骼世界矩阵，场景世界）。"""
    return (matrix[3], matrix[7], matrix[11])


def run_dump():
    """跑一次 eval_probe 拿逐帧世界矩阵。

    rc 不参与判定：本模块判的是**产物内容**（dump 出的世界位置）。--dump_frames 在算子跑到判定之后
    才落盘，所以即使有别的自检红，这份 dump 仍然可读；这里仍然把它读不到当成硬失败（不是 skip）。
    """
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "t30-deform-after-physics-dump.jsonl")
    if os.path.exists(out):
        os.remove(out)
    proc = subprocess.run([MMDM, "eval_probe", "--model", MODEL, "--motion", MOTION,
                           "--frames", str(FRAMES), "--dump_frames", out],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")
    with open(out, "r", encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle if line.strip()]
    return proc, rows


class DeformAfterPhysicsFrameOrderTest(unittest.TestCase):
    """0x1000 的骨在求值输出里的世界位置 = 它自己的动画姿态（票 30 修好的那条行为）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc, rows = run_dump()
        cls.raised = {}
        for row in rows:
            cls.raised[row["frame"]] = {
                "flagged": translation_of(row["bones"][FLAGGED]),
                "plain": translation_of(row["bones"][PLAIN]),
            }

    def test_the_dump_actually_covers_every_frame(self):
        """正控：dump 必须逐帧给出所有骨的世界矩阵；空集合会让下面几条**真空**变绿。"""
        self.assertIsNotNone(self.raised, self.proc.stdout + self.proc.stderr)
        self.assertEqual(sorted(self.raised), list(range(FRAMES)),
                         "dump 没有覆盖 %d 帧：%s" % (FRAMES, sorted(self.raised)))

    def test_the_flagged_bone_follows_its_own_animation(self):
        """主断言：0x1000 的骨（模式 2 宿主）的世界位置 = 静置原点 + 动画平移，逐帧。

        票 30 之前这里是 **父骨的位置** (0,0,0) 一直不动 —— 因为第一遍把这根骨整个跳过，发布给物理的
        姿态通道里它的世界变换退化成父骨的世界变换，而模式 2 的位置正好取通道里的那个值。
        """
        for frame in sorted(self.raised):
            got = self.raised[frame]["flagged"]
            want = animated_position(frame, REST_FLAGGED)
            for axis, (a, b) in enumerate(zip(got, want)):
                self.assertAlmostEqual(
                    a, b, delta=TOL,
                    msg="帧 %d 的 '物理親あり'(0x1000) 第 %d 个分量 = %r，期望 %r（静置原点 + 0.04*frame X）"
                        "；整根骨的实测位置 = %r，同帧未开标记的对照骨 = %r。"
                        "若实测是 (0,0,0)，说明第一遍又把这根骨跳过了（通道里它的位置变成了父骨的位置）。"
                        % (frame, axis, a, b, got, self.raised[frame]["plain"]))

    def test_the_two_parents_stay_mirror_images(self):
        """两根父骨互为 z 镜像 => 世界位置必须互为 z 镜像，逐帧。

        两根骨只有**静置原点的 z 符号**（-0.4 / +0.4）与 0x1000 这一个位不同；动作给两根骨的
        都是 +0.04 X（同一个方向，见 fixture_specs.cpp 里两次 make_dense_translation_motion 的
        dx 都是 +0.04f），所以镜像只翻 z、**不**翻 x（写错会当场红 —— 本模块第一次运行就是这样红的）。
        """
        for frame in sorted(self.raised):
            flagged = self.raised[frame]["flagged"]
            plain = self.raised[frame]["plain"]
            mirror = (plain[0], plain[1], -plain[2])
            for axis, (a, b) in enumerate(zip(flagged, mirror)):
                self.assertAlmostEqual(a, b, delta=TOL,
                                       msg="帧 %d：flagged=%r 与 plain=%r 的镜像 %r 在第 %d 个分量上不同"
                                           % (frame, flagged, plain, mirror, axis))

    def test_the_unflagged_twin_satisfies_the_same_expectation(self):
        """对照（正控的另一半）：**同一条期望**在没开 0x1000 的那根骨上一直成立。

        它证明上面的期望值不是"跟着被测实现走"的：同一个模型里一根骨绿、一根骨红，差别只有那个位。
        """
        for frame in sorted(self.raised):
            got = self.raised[frame]["plain"]
            want = animated_position(frame, REST_PLAIN)
            for axis, (a, b) in enumerate(zip(got, want)):
                self.assertAlmostEqual(a, b, delta=TOL,
                                       msg="帧 %d 的 '物理親なし' 第 %d 个分量 = %r，期望 %r"
                                           % (frame, axis, a, b))


if __name__ == "__main__":
    unittest.main(verbosity=2)
