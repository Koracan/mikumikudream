#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 14：SDEF（真实球面形变）—— 用**顶点级真值锚点**验收，不是自洽。

### 真值从哪来

真值是**真实 MMD**（v9.32 x64 + MMDBridge 1.2.4）采出来的。★ 票 48 起它**就在仓库里** ★：
assets/oracle/sdef-skin/oracle.vertices.jsonl
（sha256 7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa；
真值自带的骨骼流 oracle.jsonl sha256 67468c2e7c76d617b01ba5b05d434d0e7ceb614aa8927306e1405fb913f54fe0；
采集现场（仓库外 .dsh/ground/collect/sdef-skin/out/）与入库副本**逐字节相同** —— 本次入库是**零改动**，
见 assets/oracle/README.md 的「票 48」一节）。
样机自己在仓库里：assets/fixtures/sdef-skin.pmx（sha256 2e2feea9…）、sdef-skin.vmd（d8dcf289…）。

下面 TRUTH_ABS_DELTA 就是那份文件里逐帧读出来的 dist(v[f][21], v[f][22])：

    python -c "import json,math;d={(r['frame'],r['vertex']):r['p'] for r in map(json.loads,open(r'<...>/oracle.vertices.jsonl',encoding='utf-8'))};print([math.dist(d[(f,21)],d[(f,22)]) for f in range(41)])"

### ★ 顶点流比骨骼流晚 1 帧 ★

票 14 的 Comment 第 2 条（真值实测）：V(f) = skin(A(f-1))（f=1..40 最大误差 8.1e-08）。
所以**我们第 f 帧的姿态**对应真值的**第 f+1 帧顶点样本**，本文件的锚点表就按这个位移对齐。
不做这个位移会让 f15 的读数从 9.963e-03 变成 ~1.142e-02（14% 的假偏差）。

### 为什么这不是自洽

* 断言的是**外部实现（MMD 自己）**采出来的坐标，不是我们这套公式跑出来的；
* 断言的是 |v21 - v22| 这个**差值本身**：顶点 21 = BDEF2(0.5/0.5)、顶点 22 = SDEF(0.5/0.5)，
  两者静置位置 / 骨 / 权重**逐位相同**（本文件也实测断言了这条前提）⇒ 差值就是 SDEF 的补正本身，
  不需要任何「挑哪个姿态 / 怎么归一化」的假设。

### 三种反证（实测数字写在票 14 的 Comments 里）

1. 把 src/eval/skinning.cpp 的 SDEF 分支**短路成 BDEF2** ⇒
   test_sdef_correction_matches_mmd_truth_anchors 红（修之前我们就是这个行为：41 帧恒 0）。
2. **去掉读入变换**（把 PMX 的 R0/R1 直接喂进运行期公式）⇒ 同一个用例红，实测差 **0.15**
   （比按 BDEF2 处理还糟）。
3. **BDEF2 顶点 21 不受影响** ⇒ test_bdef2_twin_is_untouched 在两个方向上钉住：它必须命中
   独立实现的 BDEF2 混合、且与 v22 的差必须命中真值（而 v22 **不许**命中 BDEF2 混合）。
"""
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "sdef-skin.pmx")
MOTION = os.path.join(FIXTURES, "sdef-skin.vmd")

MODEL_SHA256 = "2e2feea9dbc4379468b4baf84f85f761d65af99098731486b9cb63d81a4bd09e"
MOTION_SHA256 = "d8dcf289db147ac409010bdb942b1fee119efc1898e6b92c48499df28a4fb35e"
# 真值文件（★ 票 48 起在**仓库里**：assets/oracle/sdef-skin/oracle.vertices.jsonl ★）。
# 历史：先是相对 cwd 的 `.dsh/ground/...`（那条路径**从来没被读过**，sha256 只是纸面记账），
# 再改成走 ground_truth 的唯一定位实现；★ 入库之后那条依赖没有了 ⇒ 本文件**不再 import ground_truth**：
# 这份字节连同它的 sha256 一起随仓库走（换机器也跑得起来，0 skip）。
TRUTH_SOURCE = os.path.join(ROOT, "assets", "oracle", "sdef-skin", "oracle.vertices.jsonl")
TRUTH_SOURCE_SHA256 = "7f5247a7c21f0d5fb4f9d49cf2a13972e6571ab09713543bc152b7b6344065aa"

# 真值 |v21 - v22|，真值**顶点帧** 0..40（= 姿态帧 -1）；来源见模块 docstring。
# 单调不减；f15 = 9.962935168e-03、f29 = 3.852829899e-02、f40 = 7.162526111e-02（票面记的 9.963e-03 等）。
TRUTH_ABS_DELTA = [
    0.000000000e+00,  # f0  （静置）
    0.000000000e+00,  # f1  （3 度：两根骨的相对旋转还太小，落在 float32 噪声里）
    5.139748990e-05,  # f2  （6 度）
    2.055585757e-04,
    4.624092731e-04,
    8.217044754e-04,
    1.283297575e-03,
    1.846759108e-03,
    2.511783596e-03,
    3.277843060e-03,
    4.144499314e-03,
    5.111094369e-03,
    6.177055206e-03,
    7.341503605e-03,
    8.603772795e-03,
    9.962935168e-03,  # f15 （姿态帧 14 = 42 度）票面的 9.963e-03
    1.141811533e-02,
    1.296821263e-02,
    1.461217508e-02,
    1.634902718e-02,
    1.817744749e-02,
    2.009623996e-02,
    2.210398577e-02,
    2.419945870e-02,
    2.638107281e-02,
    2.864743411e-02,
    3.099700462e-02,
    3.342813912e-02,
    3.593910775e-02,
    3.852829899e-02,  # f29 （姿态帧 28 = 84 度）票面的 3.853e-02
    4.119384245e-02,
    4.393393811e-02,
    4.674688410e-02,
    4.963039324e-02,
    5.258280108e-02,
    5.560199595e-02,
    5.868583522e-02,
    6.183221124e-02,
    6.503904336e-02,
    6.830417738e-02,
    7.162526111e-02,  # f40 （姿态帧 39 = 117 度）票面的 7.163e-02
]

# 容差：锚点用 1e-6，**先量后定**。
#   实测最大 |我们 - 真值（位移对齐后）| = 7.05e-08（41 帧全扫，见票 14 的 Comments），
#   ⇒ 1e-6 给了 14 倍余量；误差源是 float32 求值（坐标量级 1）+ 真值本身是 float32 且经过 MMD。
#   两道反证信号都比容差大 4 个数量级以上：短路成 BDEF2 ⇒ 差 9.96e-03..7.16e-02；
#   去掉读入变换 ⇒ 差 0.15。所以容差既不是「为了让谁变绿」放出来的，也不会漏掉这两种错。
TOL_TRUTH = 1e-6
# 独立实现的 BDEF1/2/4 交叉核对（Python double vs 我们的 float32）：全扫实测最大 1.54e-07。
TOL_BDEF = 1e-6


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def dist(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


# ---- 独立的 PMX 顶点段读取器（只走顶点段；与 src/io 那一侧无关）------------------------------


def read_pmx_vertices(path):
    """按 PMX 头部声明的宽度逐顶点读；SDEF 多读 C/R0/R1（各 f3）。独立于被测代码。"""
    data = read_bytes(path)
    assert data[:4] == b"PMX ", path
    offset = 4
    (version,) = struct.unpack_from("<f", data, offset)   # 只做完整性检查
    del version
    offset += 4
    setting_count = data[offset]
    offset += 1
    globals_ = data[offset:offset + setting_count]
    offset += setting_count
    assert setting_count == 8, path
    additional_uv = globals_[1]
    bone_index_size = globals_[5]
    for _ in range(4):                                    # 4 段文本（名前/コメント）
        (length,) = struct.unpack_from("<i", data, offset)
        offset += 4 + length
    (count,) = struct.unpack_from("<i", data, offset)
    offset += 4

    def read_index(width):
        nonlocal offset
        value = int.from_bytes(data[offset:offset + width], "little", signed=(width == 4))
        offset += width
        return value

    vertices = []
    for _ in range(count):
        position = struct.unpack_from("<3f", data, offset)
        offset += 12 + 12 + 8 + 16 * additional_uv
        skin_type = data[offset]
        offset += 1
        record = {"type": skin_type, "position": position}
        if skin_type == 0:
            record["bones"] = [read_index(bone_index_size)]
            record["weights"] = [1.0]
        elif skin_type in (1, 3):
            record["bones"] = [read_index(bone_index_size), read_index(bone_index_size)]
            (w0,) = struct.unpack_from("<f", data, offset)
            offset += 4
            record["weights"] = [w0, 1.0 - w0]
            if skin_type == 3:
                record["c"] = struct.unpack_from("<3f", data, offset)
                offset += 12
                record["r0"] = struct.unpack_from("<3f", data, offset)
                offset += 12
                record["r1"] = struct.unpack_from("<3f", data, offset)
                offset += 12
        elif skin_type in (2, 4):
            record["bones"] = [read_index(bone_index_size) for _ in range(4)]
            record["weights"] = list(struct.unpack_from("<4f", data, offset))
            offset += 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        offset += 4                                         # edge scale
        vertices.append(record)
    assert offset <= len(data), path
    return vertices


# ---- 独立实现的 BDEF1/2/4（Python double，用来交叉核对「非 SDEF 那条路径没被动过」）--------


def mat_from_m(m):
    return [[m[4 * i + j] for j in range(4)] for i in range(4)]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def mat_inverse_rigid(g):
    rotation = [[g[i][j] for j in range(3)] for i in range(3)]
    translation = [g[i][3] for i in range(3)]
    transposed = [[rotation[j][i] for j in range(3)] for i in range(3)]
    inverse_t = [-sum(transposed[i][k] * translation[k] for k in range(3)) for i in range(3)]
    return [[transposed[i][j] for j in range(3)] + [inverse_t[i]] for i in range(3)] + [[0.0, 0.0, 0.0, 1.0]]


def transform_point(m, p):
    return tuple(sum(m[i][j] * p[j] for j in range(3)) + m[i][3] for i in range(3))


def bdef_blend(vertex, matrices, rest_matrices):
    """BDEF1/2/4 的线性混合（PMX 原义）。SDEF 顶点不走这里（那正是被验收的东西）。"""
    weight_sum = sum(vertex["weights"])
    if weight_sum <= 0.0:
        return tuple(vertex["position"])
    acc = [0.0, 0.0, 0.0]
    for bone, weight in zip(vertex["bones"], vertex["weights"]):
        if weight == 0.0:
            continue
        skinning = mat_mul(matrices[bone], mat_inverse_rigid(rest_matrices[bone]))
        point = transform_point(skinning, vertex["position"])
        for k in range(3):
            acc[k] += weight * point[k]
    return tuple(acc)


class SdefRealSphericalDeformTest(unittest.TestCase):
    """跑一次 dump_bones --vertices 的产物，供各条用例共用（测试缝只有 CLI）。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise unittest.SkipTest("mmdm.exe 不存在（需要先构建）：%s" % MMDM)
        cls._tmp = tempfile.TemporaryDirectory()
        bones_path = os.path.join(cls._tmp.name, "bones.jsonl")
        vertices_path = os.path.join(cls._tmp.name, "vertices.jsonl")
        argv = [MMDM, "dump_bones", "--model", MODEL, "--motion", MOTION,
                "--start", "0", "--end", "40", "--output", bones_path,
                "--vertices", vertices_path]
        proc = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise AssertionError("dump_bones 失败：%s%s" % (proc.stdout or "", proc.stderr or ""))
        cls.our_vertices = [row["v"] for row in cls._load_rows(vertices_path)]
        cls.bones = {}
        for row in cls._load_rows(bones_path):
            cls.bones[(row["frame"], row["idx"])] = mat_from_m(row["m"])
        cls.vertex_records = read_pmx_vertices(MODEL)
        # 静置姿态（本工程约定：bind 的世界矩阵 = 平移(骨骼静置原点)，旋转恒为单位）
        cls.rest = []
        for origin in ((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.5, 1.0, 0.0)):
            matrix = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
            matrix[0][3], matrix[1][3], matrix[2][3] = origin
            cls.rest.append(matrix)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @staticmethod
    def _load_rows(path):
        with open(path, "r", encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def exercise_matrices(self, frame):
        return {bone: self.bones[(frame, bone)] for bone in range(len(self.rest))}

    # ---- 前提：样机确实是「只差蒙皮类型」的孪生顶点 -------------------------------------

    def test_fixture_premise_is_a_bit_identical_twin_pair(self):
        """v21 = BDEF2(0.5/0.5)、v22 = SDEF(0.5/0.5)：静置位置 / 骨 / 权重逐位相同，只有类型与 C/R0/R1 不同。

        这条是**锚点成立的前提**：不成立时 |v21 - v22| 就不再等于「SDEF 的补正本身」。
        样机字节由 manifest / provenance 钉着（这里也顺手核 sha256）。
        """
        for path, want in ((MODEL, MODEL_SHA256), (MOTION, MOTION_SHA256)):
            digest = hashing.sha256_bytes(read_bytes(path))
            self.assertEqual(digest, want, "%s 的 sha256 变了 ⇒ 本文件的真值锚点不再适用" % path)
        self.assertEqual(len(self.vertex_records), 24)
        v21, v22 = self.vertex_records[21], self.vertex_records[22]
        self.assertEqual(v21["type"], 1, "顶点 21 必须是 BDEF2")
        self.assertEqual(v22["type"], 3, "顶点 22 必须是 SDEF")
        self.assertEqual(v21["position"], v22["position"], "孪生顶点的静置位置必须逐位相同")
        self.assertEqual(v21["bones"], v22["bones"], "孪生顶点的骨必须相同")
        self.assertEqual(v21["weights"], v22["weights"], "孪生顶点的权重必须相同")
        self.assertEqual(v21["bones"], [1, 2], "骨对 = (腕元, 肘)")
        self.assertEqual([round(w, 6) for w in v22["weights"]], [0.5, 0.5])
        self.assertEqual([round(x, 6) for x in v22["c"]], [0.5, 1.0, 0.0], "C = 肘的静置原点")
        want = struct.unpack("<3f", struct.pack("<3f", 0.35, 1.0, 0.0))
        self.assertEqual(v22["r0"], want, "R0 = 顶点静置位置")
        self.assertEqual(v22["r1"], want, "R1 = 顶点静置位置")
        self.assertEqual([record["type"] for record in self.vertex_records].count(3), 1,
                         "本样机恰好 1 个 SDEF 顶点（其余 23 个是 BDEF1/2/4）")

    # ---- 1 主用例：|v21 - v22| 对上真值（位移对齐）-------------------------------------

    def test_sdef_correction_matches_mmd_truth_anchors(self):
        """★ 主断言：逐帧 |v21 - v22| 必须落在**真值**附近（不是自洽、不是快照）。

        顶点流比骨骼流晚 1 帧（模块 docstring / 票 14 Comment 2）⇒ 我们第 f 帧 ↔ 真值第 f+1 帧。
        """
        # 先证「这份真值是**关于这份字节**的」：入库的字节被 sha256 钉住（改一个字节 / 文件不在 ⇒ 红，
        # 不再是"从不执行的记账"，也不再依赖仓库外的真值现场）。
        truth_path = TRUTH_SOURCE
        self.assertTrue(os.path.isfile(truth_path), "库内真值不在：%s" % truth_path)
        self.assertEqual(hashing.sha256_bytes(read_bytes(truth_path)), TRUTH_SOURCE_SHA256,
                         "真值文件被改动过：%s ⇒ 本文件的真值锚点（TRUTH_ABS_DELTA）不再适用" % truth_path)
        self.assertEqual(len(self.our_vertices), 41, "必须覆盖帧 0..40")
        ours = [dist(row[21], row[22]) for row in self.our_vertices]
        # 静置帧：两条公式都还原成原始顶点 ⇒ 差必须是 0（实测逐位 0；这里留 1e-9 的浮点余地）
        self.assertLessEqual(ours[0], 1e-9, "静置帧两条公式必须同解（差 0.000e+00）")
        worst = 0.0
        worst_at = None
        for frame in range(0, 40):                            # 我们的 f=0..39 ↔ 真值 f+1=1..40
            truth = TRUTH_ABS_DELTA[frame + 1]
            error = abs(ours[frame] - truth)
            if error > worst:
                worst, worst_at = error, frame
            self.assertLessEqual(
                error, TOL_TRUTH,
                "帧 %d（真值顶点帧 %d）：|v21-v22| = %.9e，真值 = %.9e，差 = %.3e > %.1e"
                % (frame, frame + 1, ours[frame], truth, error, TOL_TRUTH))
        print("帧 0..39 vs 真值（位移对齐）：最大差 %.3e @ 我们的帧 %s" % (worst, worst_at))
        # 票面点名的三个锚点，逐点再钉一次（带名字，失败信息可读）
        for frame, truth, label in ((14, 9.962935168e-03, "真值 f15 = 9.963e-03"),
                                    (28, 3.852829899e-02, "真值 f29 = 3.853e-02"),
                                    (39, 7.162526111e-02, "真值 f40 = 7.163e-02")):
            print("  我们的帧 %d：|v21-v22| = %.9e（%s）" % (frame, ours[frame], label))
            self.assertAlmostEqual(ours[frame], truth, delta=TOL_TRUTH,
                                   msg="我们的帧 %d 必须对上 %s" % (frame, label))
        # **单调不减**：MMD 的补正全程单向，不许来回摆（真值的形状）
        for frame in range(1, 40):
            self.assertGreaterEqual(ours[frame] + TOL_TRUTH, ours[frame - 1],
                                    "帧 %d 比帧 %d 小 ⇒ 补正反向了（真值单调）" % (frame, frame - 1))
        # **方向**：真值说 SDEF 把 v22 沿「回到肘」的方向拉（票 14 Comment 3）。
        #   这里用我们自己的**骨世界矩阵**取肘的位置；真值侧的同一读数见 Comment（同向到 4 位小数）。
        for frame, want in ((14, [0.93358, 0.35837, 0.0]), (28, [0.74314, 0.66913, 0.0]),
                            (30, [0.70711, 0.70711, 0.0])):
            elbow = [self.bones[(frame, 2)][k][3] for k in range(3)]
            pull = unit([elbow[k] - self.our_vertices[frame][22][k] for k in range(3)])
            for k in range(3):
                self.assertAlmostEqual(pull[k], want[k], delta=1e-3,
                                       msg="帧 %d 的补正方向第 %d 个分量：%s vs 真值 %s" % (frame, k, pull, want))

    # ---- 2 BDEF2 顶点 21 不受影响 ------------------------------------------------------

    def test_bdef2_twin_is_untouched(self):
        """修 SDEF **不能**动 BDEF2 这条路。

        两个方向同时钉：
          (a) v21 与 v22 的差必须命中**真值**（位移对齐；v21 没跟着 SDEF 一起动）；
          (b) v21（以及另外 22 个非 SDEF 顶点）必须命中**独立实现**的 BDEF1/2/4 混合
              （用同一次 dump 的骨矩阵 + PMX 静置数据）；而 v22 **不许**命中它。
        """
        # (a) 真值锚点（v21 与 v22 的差就是 SDEF 补正；v21 若被改动，这个差就对不上）
        for frame in (14, 28, 39):
            self.assertAlmostEqual(dist(self.our_vertices[frame][21], self.our_vertices[frame][22]),
                                   TRUTH_ABS_DELTA[frame + 1], delta=TOL_TRUTH,
                                   msg="帧 %d（真值顶点帧 %d）的 |v21-v22| 必须命中真值"
                                       % (frame, frame + 1))
        # (b) 独立实现：23 个非 SDEF 顶点逐帧核对
        worst = 0.0
        worst_at = None
        for frame in range(41):
            matrices = self.exercise_matrices(frame)
            for index, vertex in enumerate(self.vertex_records):
                if vertex["type"] == 3:
                    continue
                expected = bdef_blend(vertex, matrices, self.rest)
                error = dist(expected, self.our_vertices[frame][index])
                if error > worst:
                    worst, worst_at = error, (frame, index)
                self.assertLessEqual(
                    error, TOL_BDEF,
                    "帧 %d 顶点 %d（type=%d，BDEF 路径）与独立实现的 BDEF 混合差 %.3e > %.1e"
                    % (frame, index, vertex["type"], error, TOL_BDEF))
        print("23 个非 SDEF 顶点 × 41 帧 vs 独立 BDEF 实现：最大差 %.3e @ %s" % (worst, worst_at))
        # v22 必须**不**命中 BDEF 混合（点名的反证方向：短路成 BDEF2 时它会命中，|v21-v22| 变 0）
        deviation = 0.0
        for frame in range(41):
            expected = bdef_blend(self.vertex_records[22], self.exercise_matrices(frame), self.rest)
            deviation = max(deviation, dist(expected, self.our_vertices[frame][22]))
        self.assertGreater(deviation, 7.0e-02,
                           "v22 走的是 BDEF2 语义（最大偏离独立 BDEF 混合只有 %.3e）⇒ SDEF 没生效" % deviation)
        print("v22 偏离独立 BDEF 混合最大 %.3e（真值的 SDEF 补正量级 = 7.2e-02）" % deviation)


if __name__ == "__main__":
    unittest.main(verbosity=2)
