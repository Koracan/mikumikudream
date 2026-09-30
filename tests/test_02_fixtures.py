#!/usr/bin/env python3
"""票 02 的 CLI 缝测试：测试样机生成器（plan §7 —— 只通过 subprocess 跑 mmdm）。

覆盖：生成的样机存在且非空、魔数正确、生成器内置的**独立字节校验器**全绿、
畸变样本按预期被拒、两次生成逐位相同（确定性）、以及「落进仓库的 assets/fixtures 与
当前代码生成出来的字节完全一致」——**除了登记在案的历史负例**（票 26：它们的锚是 manifest 的
`pollution.frozen_sha256`，不是生成器的输出；理由见用例与 assets/fixtures/README.md）。

跑法：<python> tests/run_all.py（或 cmd /c tools\test.bat）。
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

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import hashing  # noqa: E402 —— 唯一的 sha256 实现（只算字节；见 ADR-0016）

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = os.path.join(ROOT, "build", "t02_fixtures_tests")
COMMITTED = os.path.join(ROOT, "assets", "fixtures")

FIXTURES = [
    "single-body-drop",
    "single-joint-pendulum",
    "chain-hang",
    "single-leg-ik",
    "append-chain",
    "collision-pair",
    "pmx21-soft-body",
]
# ★ 票 55 ★ 本轮新增的样机。**不**并进上面的 FIXTURES：那一份的语义是「票 02 那 7 份
# PMX+VMD 对齐的样机」，它带的检查里有「每份的相机轨与 IK 轨都有键」这类**只对那一批成立**的前提。
# 新样机在这里单独列名，一起进「存在且非空 / 魔数 / 独立校验器 / 严格解析器」这几条。
#   * NEW_PMX_VMD：PMX + VMD 成对的（内容丰富 / 退化夹取）；
#   * NEW_VMD_ONLY：has_pmx=false，只贡献动作（two-key-attribution 复用 single-leg-ik.pmx；
#     票 55b 的 shrinkable-tail 复用 content-rich.pmx）。
NEW_PMX_VMD = [
    "content-rich",
    "degenerate-clamp",
]
NEW_VMD_ONLY = [
    "two-key-attribution",
    "shrinkable-tail",
]
MALFORMED = [
    "truncated-bone.pmx",
    "bad-bone-ref.pmx",
    "width-mismatch.pmx",
    "old-soft-body-width-bug.pmx",
    "bad-vmd-counts.vmd",
]


def run_generate(out_dir):
    shutil.rmtree(out_dir, ignore_errors=True)
    proc = subprocess.run(
        [MMDM, "generate_fixtures", "--output-dir", out_dir],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def polluted_entries(fixtures_dir):
    """manifest 里 `pollution` 非空的条目（= 登记在案的**历史负例**，也就是被冻结的那些），名字 -> 条目。

    冻结名单**不在这里另写**：它就是 manifest 的这个字段（票 26 的口径 —— 一个事实只有一份活副本）。
    """
    manifest = json.loads(read_bytes(os.path.join(fixtures_dir, "manifest.json")).decode("utf-8"))
    return {entry["path"].split("assets/fixtures/", 1)[1]: entry
            for entry in manifest["fixtures"] if entry.get("pollution")}


def frozen_fixture_registry(fixtures_dir):
    """冻结样机的登记表（名字 -> **冻结 sha256**）：manifest 的 `pollution.frozen_sha256`。

    为什么锚必须换（票 26 / 票 24 的后果）：票 24 修好了相机键 24 字节插值块的**组内字节序**，
    于是「提交的样机 == 当前代码生成出来的字节」这条判据对这 9 份**前提本身不再成立** —— 它们的
    字节是**当时真正喂给 MMD 的字节**（sha256 被 manifest 与已入库的真值 provenance 钉着），
    写侧一改，当前代码就再也生成不出它们；而重造会断掉「真值 ↔ 它当时消费的输入」这条链
    （相机段的**内容**是否也参与决定 MMD 的读取行为至今没有定论：plan §21.5 的 `ikoff-goodcam`
    实验已取消）。⇒ 锚从「生成器输出」换成「冻结常量」：不再重造、也不许手工改字节。

    注意 manifest 条目里的 `sha256` 是**另**一个东西：本次生成器运行产出的字节的摘要
    （manifest 的 `note` 写着）。对冻结的那 9 份它与提交字节**本来就不同**，那正是「生成器再也
    重现不了它们」的可核查记录；**提交字节的锚是 `pollution.frozen_sha256`**。
    """
    registry = {}
    for name, entry in polluted_entries(fixtures_dir).items():
        pollution = entry["pollution"]
        value = pollution.get("frozen_sha256") if isinstance(pollution, dict) else ""
        registry[name] = value or ""
    return registry


def read_pmx_bones(path):
    """只走 PMX 头部 + 顶点段 + 骨骼段，取出每根骨的原名/英语名/父骨/付与父骨。

    这是**独立的**最小实现（不调用 C++ 校验器），所以能抓到「VMD 用了英语名」这类语义错误。
    """
    data = read_bytes(path)
    assert data[:4] == b"PMX ", path
    setting_count = data[8]
    encoding = data[9]
    additional_uv = data[10]
    vertex_index_size = data[11]
    texture_index_size = data[12]
    bone_index_size = data[14]  # 头部第 4 个宽度：蒙皮/骨骼/付与/IK 都用它
    off = 9 + setting_count  # globals：encoding + additional_uv + 6 个索引宽度

    def text(at):
        length = int.from_bytes(data[at:at + 4], "little")
        raw = data[at + 4:at + 4 + length]
        at += 4 + length
        if encoding == 0:
            return raw.decode("utf-16-le", "replace"), at
        return raw.decode("utf-8", "replace"), at

    for _ in range(4):  # name / name_en / comment / comment_en
        _value, off = text(off)
    vertex_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(vertex_count):
        off += 12 + 12 + 8 + additional_uv * 16
        skin_type = data[off]
        off += 1
        # 蒙皮的骨骼索引用 bone_index_size（不是 vertex_index_size）
        if skin_type == 0:      # BDEF1
            off += bone_index_size
        elif skin_type == 1:    # BDEF2
            off += bone_index_size * 2 + 4
        elif skin_type == 2:    # BDEF4
            off += bone_index_size * 4 + 16
        elif skin_type == 3:    # SDEF
            off += bone_index_size * 2 + 4 + 36
        elif skin_type == 4:    # QDEF
            off += bone_index_size * 4 + 16
        else:
            raise AssertionError("unknown skinning type %d in %s" % (skin_type, path))
        off += 4  # edge scale
    # 面索引段
    index_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + index_count * vertex_index_size
    # 纹理段（只有路径字符串）
    texture_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(texture_count):
        _value, off = text(off)
    # 材质段
    material_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    for _ in range(material_count):
        _value, off = text(off)   # name
        _value, off = text(off)   # name_en
        off += 16 + 12 + 4 + 12   # diffuse / specular / specularity / ambient
        off += 1                  # draw flag
        off += 16 + 4             # edge color / edge size
        off += texture_index_size * 2 + 1        # diffuse texture / sphere texture / sphere mode
        common_toon = data[off]
        off += 1
        off += 1 if common_toon else texture_index_size  # toon 引用：共用 toon 时是 1 字节
        _value, off = text(off)   # memo
        off += 4                  # 该材质的索引数
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for _ in range(bone_count):
        name, off = text(off)
        name_en, off = text(off)
        off += 12  # origin
        parent = int.from_bytes(data[off:off + bone_index_size], "little")
        off += bone_index_size
        off += 4  # deform layer
        flags = int.from_bytes(data[off:off + 2], "little")
        off += 2
        off += bone_index_size if (flags & 0x0001) else 12  # tail is bone / tail offset
        append_parent = -1
        if flags & (0x0100 | 0x0200):
            append_parent = int.from_bytes(data[off:off + bone_index_size], "little")
            off += bone_index_size + 4
        if flags & 0x0400:
            off += 12
        if flags & 0x0800:
            off += 24
        if flags & 0x2000:
            off += 4
        if flags & 0x0020:
            off += bone_index_size + 4 + 4
            link_count = int.from_bytes(data[off:off + 4], "little")
            off += 4
            for _ in range(link_count):
                off += bone_index_size
                has_limit = data[off]
                off += 1
                if has_limit:
                    off += 24
        bones.append({"name": name, "name_en": name_en, "parent": parent, "append_parent": append_parent})
    return bones


def read_vmd_names(path):
    """VMD 的骨骼键/形态键名字，按 CP932 **严格**解码（截断产生非法字节会直接抛异常）。"""
    data = read_bytes(path)
    off = 50
    bone_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    bones = []
    for _ in range(bone_count):
        bones.append(data[off:off + 15].split(b"\x00")[0].decode("cp932"))
        off += 111
    morph_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    morphs = []
    for _ in range(morph_count):
        morphs.append(data[off:off + 15].split(b"\x00")[0].decode("cp932"))
        off += 23
    return {"bones": bones, "morphs": morphs}


def read_vmd_tracks(path):
    """按字节解析 VMD 的各段（独立于 C++ 校验器的最小实现，用于逐字段断言相机轨与 IK 键）。

    骨骼键 111 字节 / 形态键 23 字节 / 相机键 61 字节 / IK 条目 21 字节。
    """
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", path
    off = 50
    for size in (111, 23):  # 骨骼键、形态键
        count = int.from_bytes(data[off:off + 4], "little")
        off += 4 + count * size
    camera_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    cameras = []
    for _ in range(camera_count):
        cameras.append({
            "frame": int.from_bytes(data[off:off + 4], "little"),
            "distance": struct.unpack_from("<f", data, off + 4)[0],
            "position": struct.unpack_from("<3f", data, off + 8),
            "rotation": struct.unpack_from("<3f", data, off + 20),
            "interp": bytes(data[off + 32:off + 56]),
            "fov": int.from_bytes(data[off + 56:off + 60], "little", signed=True),
        })
        off += 61
    light_count = int.from_bytes(data[off:off + 4], "little")
    off += 4 + light_count * 28
    off += 4  # 自阴影段（本工具不产生）
    ik_count = int.from_bytes(data[off:off + 4], "little")
    off += 4
    ik_keys = []
    for _ in range(ik_count):
        frame = int.from_bytes(data[off:off + 4], "little")
        visible = data[off + 4] != 0
        entries = int.from_bytes(data[off + 5:off + 9], "little")
        off += 9
        enables = []
        for _ in range(entries):
            name = data[off:off + 15].split(b"\x00")[0].decode("cp932", "replace")
            enables.append((name, data[off + 20] != 0))
            off += 21
        ik_keys.append({"frame": frame, "visible": visible, "enables": enables})
    return cameras, ik_keys, off, len(data)


class FixtureGenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out_a = os.path.join(WORK, "a")
        cls.out_b = os.path.join(WORK, "b")
        cls.rc_a, cls.log_a = run_generate(cls.out_a)
        cls.rc_b, cls.log_b = run_generate(cls.out_b)

    def test_operator_exits_zero_and_verifier_is_green(self):
        self.assertEqual(self.rc_a, 0, "generate_fixtures 退出码不为 0:\n" + self.log_a)
        self.assertNotIn("[FAIL]", self.log_a, "生成器自校验报了失败:\n" + self.log_a)
        ok_lines = [line for line in self.log_a.splitlines() if line.startswith("[OK]")]
        self.assertGreaterEqual(len(ok_lines), 15, "自校验的 [OK] 行太少")

    def test_every_fixture_exists_and_is_nonempty(self):
        expected = []
        for name in FIXTURES:
            expected.append(name + ".pmx")
            expected.append(name + ".vmd")
        expected.append("collision-pair.b.pmx")
        for name in NEW_PMX_VMD:
            expected.append(name + ".pmx")
            expected.append(name + ".vmd")
        for name in NEW_VMD_ONLY:
            expected.append(name + ".vmd")
        expected.extend(["manifest.json", "README.md"])
        expected.extend(os.path.join("malformed", name) for name in MALFORMED)
        for rel in expected:
            path = os.path.join(self.out_a, rel)
            self.assertTrue(os.path.isfile(path), "缺少产物: " + rel)
            self.assertGreater(os.path.getsize(path), 0, "产物为空: " + rel)

    def test_magic_numbers(self):
        # PMX 只有「有 PMX」的那些（has_pmx=false 的条目只贡献一份动作）。
        for name in FIXTURES + NEW_PMX_VMD:
            pmx = read_bytes(os.path.join(self.out_a, name + ".pmx"))
            self.assertEqual(pmx[:4], b"PMX ", name + ".pmx 魔数不对")
            version = int.from_bytes(pmx[4:8], "little")
            self.assertIn(version, (0x40000000, 0x40066666), name + ".pmx 版本不是 2.0/2.1")
        for name in FIXTURES + NEW_PMX_VMD + NEW_VMD_ONLY:
            vmd = read_bytes(os.path.join(self.out_a, name + ".vmd"))
            self.assertEqual(vmd[:20], b"Vocaloid Motion Data", name + ".vmd 签名不对")
            self.assertEqual(vmd[20:25], b" 0002", name + ".vmd 不是 0002")

    def test_independent_byte_verifier_accepts_every_fixture(self):
        for name in FIXTURES:
            self.assertIn("[OK] fixtures/" + name + ".pmx", self.log_a, name + ".pmx 没有被独立校验器验过")
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd 没有被独立校验器验过")
        self.assertIn("[OK] fixtures/collision-pair.b.pmx", self.log_a)
        for name in NEW_PMX_VMD:
            self.assertIn("[OK] fixtures/" + name + ".pmx", self.log_a, name + ".pmx 没被独立校验器验过")
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd 没被独立校验器验过")
        for name in NEW_VMD_ONLY:
            self.assertIn("[OK] fixtures/" + name + ".vmd", self.log_a, name + ".vmd 没被独立校验器验过")

    def test_malformed_samples_are_rejected_with_a_reason(self):
        for name in MALFORMED:
            marker = "[OK] malformed/" + name + " rejected as expected:"
            line = next((l for l in self.log_a.splitlines() if l.startswith(marker)), None)
            self.assertIsNotNone(line, "畸变样本没有被拒绝: " + name + "\n" + self.log_a)
            self.assertGreater(len(line.split(":", 1)[1].strip()), 5, "拒绝理由太空: " + line)

    def test_two_runs_are_bit_identical(self):
        self.assertEqual(self.rc_b, 0, self.log_b)
        tree_a = self._tree(self.out_a)
        tree_b = self._tree(self.out_b)
        self.assertEqual(sorted(tree_a), sorted(tree_b), "两次生成的文件集合不同")
        for rel in sorted(tree_a):
            self.assertEqual(read_bytes(os.path.join(self.out_a, rel)),
                             read_bytes(os.path.join(self.out_b, rel)),
                             "两次生成的字节不同: " + rel)

    def test_committed_assets_match_the_current_code(self):
        """仓库里的 assets/fixtures 必须与**当前代码**一致 —— 除了登记在案的冻结样机。

        两类文件的锚不同（票 24 修好相机插值块的组内字节序之后，这一条才成立）：
          * **未冻结**样机：锚 = 当前代码的生成器输出（本用例的原强度，一个字没松）；
          * **登记在案的冻结样机**（manifest 的 `pollution` 非空 = 历史负例）：锚 = **登记表里的
            冻结值**（`pollution.frozen_sha256`）。理由：它们的字节是**当时真正喂给 MMD 的字节**
            （sha256 被 manifest 与已入库的真值 provenance 钉着），而写侧一改，生成器就不再能重现
            它们 ——「提交的样机 == 生成器输出」这条**前提本身**不再成立，不能靠重造来凑绿（重造会
            断掉「真值 ↔ 它当时消费的输入」这条链；相机段**内容**是否参与决定 MMD 的读取行为至今
            没有定论）。
        判据不另写清单：冻结名单与冻结值都只从 manifest 的 `pollution` 字段读（一个事实只有一份
        活副本）；名字集合写死的那一份在 tests/test_fixture_channel_discipline.py 里。
        """
        self.assertTrue(os.path.isdir(COMMITTED), "仓库里没有 assets/fixtures")
        # .gitattributes 是仓库的一部分，不是生成物。
        tree_committed = [f for f in self._tree(COMMITTED) if not f.startswith(".")]
        tree_fresh = self._tree(self.out_a)
        self.assertEqual(sorted(tree_committed), sorted(tree_fresh),
                         "assets/fixtures 与刚生成的文件集合不同（需要重新生成并提交）")
        frozen = frozen_fixture_registry(COMMITTED)
        registered = polluted_entries(COMMITTED)
        self.assertEqual(sorted(frozen), sorted(registered),
                         "冻结整份名单自相矛盾：manifest 的 pollution 条目与其中的冻结值对不上")
        self.assertTrue(frozen, "manifest 里一条冻结登记都没有？历史负例必须按值锚定")
        dangling = sorted(name for name in frozen if name not in set(tree_fresh))
        self.assertEqual([], dangling, "登记表里的冻结样机在产物里根本不存在: " + ", ".join(dangling))
        for rel in sorted(tree_fresh):
            committed_bytes = read_bytes(os.path.join(COMMITTED, rel))
            if rel in frozen:
                self.assertTrue(frozen[rel], rel + " 登记在案却没有冻结值（pollution.frozen_sha256 为空）")
                self.assertEqual(frozen[rel], hashing.sha256_bytes(committed_bytes),
                                 rel + " 的字节漂了 —— 它是登记在案的历史负例（不是模板，相机块里是"
                                       "票 24 之前的旧字节序）：只许按登记表里的冻结值锚定，不许重造，"
                                       "也不许手工改字节")
                continue
            self.assertEqual(committed_bytes, read_bytes(os.path.join(self.out_a, rel)),
                             "assets/fixtures 与当前代码生成的不一致: " + rel)

    def test_manifest_matches_the_files_it_describes(self):
        manifest = json.loads(read_bytes(os.path.join(self.out_a, "manifest.json")).decode("utf-8"))
        self.assertTrue(manifest["fixtures"], "manifest 里没有 fixtures")
        seen = set()
        for entry in manifest["fixtures"]:
            rel = entry["path"].split("assets/fixtures/", 1)[1]
            self.assertNotIn(rel, seen, "manifest 里有重复条目: " + rel)
            seen.add(rel)
            data = read_bytes(os.path.join(self.out_a, rel))
            self.assertEqual(hashing.sha256_bytes(data), entry["sha256"], rel + " 的 sha256 对不上")
            # 登记在案的历史负例必须**带锚**（票 26）：没有冻结值 = 漂移抓不到，这条登记是空的。
            # 注意这里比的是**本次生成**的字节；提交字节的锚由 test_committed_assets_match_the_current_code 验。
            if entry.get("pollution"):
                pollution = entry["pollution"]
                value = pollution.get("frozen_sha256") if isinstance(pollution, dict) else ""
                self.assertTrue(value, rel + " 登记了 pollution 却没有 pollution.frozen_sha256")
                self.assertEqual(64, len(value), rel + " 的冻结 sha256 长度不对")
                self.assertTrue(pollution.get("note"), rel + " 的 pollution 没有写明原因（note 为空）")
            self.assertIn("counts", entry)
            self.assertTrue(entry["purpose"], rel + " 没有用途说明")
        for entry in manifest["malformed"]:
            rel = "malformed/" + entry["path"].rsplit("/", 1)[1]
            self.assertTrue(os.path.isfile(os.path.join(self.out_a, rel)), "manifest 提到的畸变文件不存在")
            self.assertIn(entry["expected"], ("parse-error", "semantic-problem"))
            self.assertTrue(entry["observed"])

    def test_vmd_bone_names_are_the_pmx_original_names(self):
        for name in FIXTURES:
            bones = read_pmx_bones(os.path.join(self.out_a, name + ".pmx"))
            original = [b["name"] for b in bones]
            long_names = [n for n in original if len(n.encode("cp932")) > 15]
            vmd_names = read_vmd_names(os.path.join(self.out_a, name + ".vmd"))["bones"]
            self.assertTrue(vmd_names, name + ".vmd 没有骨骼键")
            for vmd_name in vmd_names:
                if vmd_name in original:
                    continue
                # 唯一允许匹配不上的：原名超过 15 字节，VMD 只能写出它的 CP932 截断前缀
                self.assertTrue(long_names, "%s.vmd 的骨名 %r 不在模型原名里" % (name, vmd_name))
                self.assertTrue(
                    any(n.encode("cp932").startswith(vmd_name.encode("cp932")) for n in long_names),
                    "%s.vmd 的骨名 %r 不是任何原名的 CP932 前缀" % (name, vmd_name))
            # 既有日语原名又有英语名的骨骼：VMD 里必须出现原名，绝不能是英语名
            for bone in bones:
                if bone["name_en"] and bone["name_en"] != bone["name"]:
                    self.assertNotIn(bone["name_en"], vmd_names,
                                     "%s.vmd 用的是英语名 %r（MMD 按原名匹配，会一根骨都驱动不起来）"
                                     % (name, bone["name_en"]))

    def test_long_bone_name_is_unreachable_from_any_vmd(self):
        bones = read_pmx_bones(os.path.join(self.out_a, "append-chain.pmx"))
        original = [b["name"] for b in bones]
        long_names = [n for n in original if len(n.encode("cp932")) > 15]
        self.assertTrue(long_names, "append-chain 里应当有一根原名超过 15 字节的骨")
        long_name = long_names[0]
        names = read_vmd_names(os.path.join(self.out_a, "append-chain.vmd"))["bones"]
        truncated = [n for n in names if n not in original]
        self.assertEqual(len(truncated), 1, "超长原名的骨在 VMD 里只应出现一个截断串")
        cut = truncated[0]
        raw = cut.encode("cp932")  # 严格编码：截断后若产生非法 CP932 会在这里抛异常
        self.assertLessEqual(len(raw), 15)
        self.assertTrue(long_name.encode("cp932").startswith(raw), "截断串必须是原名的 CP932 前缀")
        self.assertLess(len(raw), 15, "这份样机故意让第 15 字节落在汉字中间，必须整个丢掉那个字符")
        self.assertNotIn(cut, original, "截断后的名字不应当匹配到任何骨骼（因此该骨不被动作驱动）")
        # 付与链必须由「原名 <= 15 字节」的骨承载，票 04 才能验「付与链随关键帧变化」
        driven = set(names) & set(original)
        self.assertTrue(driven, "append-chain.vmd 没有驱动任何可引用的骨")
        children = [b for b in bones if b["append_parent"] >= 0]
        self.assertTrue(children, "append-chain 里没有付与骨骼")
        # 顺着付与链往上找到「链首」（自己不再有付与父骨的那一端）：它必须被动作驱动，
        # 下游的付与子才会跟着动（票 04 验的就是这条链随关键帧变化）。
        for child in children:
            source = child["append_parent"]
            seen = set()
            while source >= 0 and bones[source]["append_parent"] >= 0 and source not in seen:
                seen.add(source)
                source = bones[source]["append_parent"]
            self.assertIn(bones[source]["name"], driven,
                          "付与链的链首 %r 没有被动作驱动，整条链不会动" % bones[source]["name"])

    def test_camera_track_has_real_keyframes(self):
        cameras, _ik, consumed, total = read_vmd_tracks(os.path.join(self.out_a, "collision-pair.vmd"))
        self.assertEqual(consumed, total, "相机段之后的字节没有对上")
        self.assertEqual([c["frame"] for c in cameras], [0, 15, 30], "相机帧号不是稀疏分布")
        self.assertTrue(any(abs(c["distance"] + 40.0) < 1e-5 for c in cameras), "没有非默认距离 -40.0")
        self.assertTrue(any(c["fov"] == 45 for c in cameras), "没有非默认视野角 45")
        self.assertGreater(len({c["position"] for c in cameras}), 1, "相机位置没有变化")
        self.assertGreater(len({c["rotation"] for c in cameras}), 1, "相机旋转没有变化")
        default_block = bytes([20, 20, 107, 107] * 6)
        self.assertTrue(any(c["interp"] != default_block for c in cameras), "相机插值块全是默认值")

    def test_ik_toggle_track_in_every_vmd(self):
        cameras, ik_keys, consumed, total = read_vmd_tracks(os.path.join(self.out_a, "single-leg-ik.vmd"))
        del cameras
        self.assertEqual(consumed, total)
        self.assertEqual([k["frame"] for k in ik_keys], [0, 15, 30])
        self.assertFalse(ik_keys[0]["enables"][0][1], "帧 0 的 IK 键必须是关闭的（票 06 的烘焙要写这个形状）")
        self.assertTrue(ik_keys[1]["enables"][0][1])
        self.assertFalse(ik_keys[2]["enables"][0][1])
        for name in FIXTURES:
            _cameras, keys, consumed2, total2 = read_vmd_tracks(os.path.join(self.out_a, name + ".vmd"))
            self.assertEqual(consumed2, total2, name + ".vmd 没有被完整读完")
            self.assertTrue(keys, name + ".vmd 里没有 IK 开关键")

    def test_manifest_lists_key_frames(self):
        manifest = json.loads(read_bytes(os.path.join(self.out_a, "manifest.json")).decode("utf-8"))
        vmd = {e["path"].rsplit("/", 1)[1]: e for e in manifest["fixtures"] if e["kind"] == "vmd"}
        self.assertEqual(vmd["collision-pair.vmd"]["key_frames"]["camera"], [0, 15, 30])
        self.assertEqual(vmd["single-leg-ik.vmd"]["key_frames"]["ik"], [0, 15, 30])
        for name in FIXTURES:
            entry = vmd[name + ".vmd"]
            self.assertTrue(entry["key_frames"]["camera"], name + ".vmd 的 manifest 没写相机帧")
            self.assertTrue(entry["key_frames"]["ik"], name + ".vmd 的 manifest 没写 IK 帧")

    @staticmethod
    def _tree(root):
        found = []
        for base, _dirs, files in os.walk(root):
            for name in files:
                found.append(os.path.relpath(os.path.join(base, name), root))
                found[-1] = found[-1].replace(os.sep, "/")
        return found


# ---------------------------------------------------------------- 严格解析器（票 02c）

STRICT_PARSER = os.path.join(ROOT, "tools", "pmx_strict_parser.py")
ALL_PMX = FIXTURES + ["collision-pair.b"] + NEW_PMX_VMD
WIDTH_SLOTS = (
    "vertex_index_size",
    "texture_index_size",
    "material_index_size",
    "bone_index_size",
    "morph_index_size",
    "rigidbody_index_size",
)


def load_strict_parser():
    """把 tools/pmx_strict_parser.py 当成独立模块加载（纯 Python，不需要 C++ 构建）。"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("mmdm_strict_pmx", STRICT_PARSER)
    module = importlib.util.module_from_spec(spec)
    # dataclass 需要能按 __module__ 回查模块，所以必须先登记再 exec。
    sys.modules["mmdm_strict_pmx"] = module
    spec.loader.exec_module(module)
    return module


class TestStrictPmxSelfConsistency(unittest.TestCase):
    """票 02c：落进仓库的样机必须能被**严格** PMX 解析器读通。

    为什么需要这条（它不需要 MMD 也能失败）：真实 MMD 对其中 5 份「载入即崩」，
    而 nanoem / mmd_tools / 我们自己的 probe 都能读 —— 那三家对错位的容忍度比 MMD 高。
    这里固定的是**唯一可判定的那部分**：

      ① 按头部声明的宽度逐段读完，结束位置必须**恰好**等于文件长度；
      ② 每一个索引字段的值必须 < 对应段的元素个数（含交叉引用）；
      ③ 每个计数字段与实际元素个数一致（含材质面数之和 == 面索引数）。

    任何一处「声明宽度 ≠ 写入宽度」都会立刻违反 ①（从那里开始整段错位）。
    """

    @classmethod
    def setUpClass(cls):
        cls.strict = load_strict_parser()

    def parse_committed(self, rel):
        path = os.path.join(COMMITTED, rel)
        with open(path, "rb") as handle:
            data = handle.read()
        return data, self.strict.parse(data, rel)

    def test_every_committed_fixture_parses_strictly_to_eof(self):
        self.assertTrue(os.path.isfile(STRICT_PARSER), "缺少严格解析器 tools/pmx_strict_parser.py")
        for name in ALL_PMX:
            rel = name + ".pmx"
            data, parsed = self.parse_committed(rel)
            self.assertEqual([], parsed.errors, "%s 严格解析失败: %s" % (rel, parsed.errors[:2]))
            self.assertEqual(len(data), parsed.end,
                             "%s 没有恰好读到文件末尾（读到 %d / 文件 %d）" % (rel, parsed.end, len(data)))
            self.assertTrue(parsed.ok, rel)

    def test_declared_width_is_the_width_every_field_is_written_with(self):
        """逐处对账：某个宽度被真正用到时，只改头部那个字节必须**读不通**。

        这才是「声明宽度 == 写入宽度」的可判定形式：如果某处写作宽度与声明不符，
        它根本不可能在声明宽度下读到 EOF；反过来，只要一个**被用到**的槽位被改宽度就立刻崩，
        就说明该槽位的每一个字段确实都按声明宽度写。
        """
        for name in ALL_PMX:
            rel = name + ".pmx"
            data, parsed = self.parse_committed(rel)
            for slot in WIDTH_SLOTS:
                used = self.strict.width_dependent_fields(data, slot, rel)
                if not used:
                    continue
                declared = parsed.widths[slot]
                for other in (1, 2, 4):
                    if other == declared:
                        continue
                    broken = bytearray(data)
                    broken[11 + WIDTH_SLOTS.index(slot)] = other  # 只改头部那一个字节
                    probe = self.strict.parse(bytes(broken), rel)
                    self.assertFalse(
                        probe.ok,
                        "%s 的 %s 声明成 %d（实际按 %d 写、共 %d 处），却仍然读得通 —— "
                        "严格解析器没有真正检查这个槽位的宽度"
                        % (rel, slot, other, declared, len(used)))

    def test_wrong_declared_width_is_rejected_negative_case(self):
        """负例：把顶点索引宽度改回「错的写法」，断言必须红。

        形状就是票 02 出现过的那类缺陷 —— **只改头部声明的宽度、不改数据**。
        这里在内存里对落盘的 append-chain.pmx 做一次（2 -> 4）：数据仍是 2 字节/索引，
        头部却声明 4 字节，面数组之后整段错位，严格解析器必须报错。
        """
        data, parsed = self.parse_committed("append-chain.pmx")
        self.assertTrue(parsed.ok, "先决条件：原文件必须自洽")
        self.assertEqual(2, parsed.widths["vertex_index_size"])

        broken = bytearray(data)
        broken[11] = 4  # 头部第 11 字节 = 顶点索引宽度；数据一个字节都不动
        probe = self.strict.parse(bytes(broken), "append-chain.pmx@wrong-width")
        self.assertFalse(probe.ok, "声明宽度与写入宽度不一致的文件竟然被接受 —— 回归断言失效")
        self.assertNotEqual(len(broken), probe.end, "错位之后不可能还恰好停在文件末尾")

        broken1 = bytearray(data)
        broken1[11] = 1  # 同一份负例换一种错法
        self.assertFalse(self.strict.parse(bytes(broken1), "append-chain.pmx@wrong-width-1").ok)

    def test_every_fixture_has_a_morph_and_an_expression_frame(self):
        """票 02c：每份样机都必须有 >= 1 个形态 + 一个 表情 表示枠（元素数 == 形态数）。

        为什么（真实 MMD 实测）：MMD 9.32 对「一个形态都没有、也没有 表情 枠」的模型，会在
        读完模型信息、点确定之后**挂住几秒然后退出**。两个独立实现（我们与 mmd_tools 4.5.14）
        写出同形状的文件都会崩；补一个顶点形态 + 一个 表情 枠之后立刻能载入。
        三份真实模型（第三方模型与两份本机模型）无一例外都是这个形状
        （历史触发点；见证已按政策移除，数字不可再生、不再作为判据）。

        这是**模型内容完整性**问题，不是编码问题 —— MMD 本身进不了 CI，但这条能进。
        """
        for name in ALL_PMX:
            rel = name + ".pmx"
            _data, parsed = self.parse_committed(rel)
            n_morphs = parsed.counts.get("morphs", 0)
            self.assertGreaterEqual(
                n_morphs, 1,
                "%s 没有任何形态 —— 真实 MMD 会在模型信息对话框之后挂住并退出（票 02c 实测）" % rel)

            frames = parsed.extra.get("frames", [])
            expression = [f for f in frames if f["name"] == "表情"]
            self.assertEqual(
                1, len(expression),
                "%s 必须恰好有一个 表情 表示枠（真实模型都有），实际 frames=%s" % (rel, frames))
            self.assertEqual(
                n_morphs, expression[0]["count"],
                "%s 的 表情 枠元素数 %d != 形态数 %d（真实模型恒等）"
                % (rel, expression[0]["count"], n_morphs))

    def test_morphs_are_not_empty_shells_and_their_indices_are_in_range(self):
        """形态不能是空壳：每个形态都要真的有 offset；顶点类 offset 的索引要在范围内。

        注意 pmx21-soft-body 的形态是 Flip / Impulse（2.1 特性，刻意这么造的），
        它们没有顶点 offset —— 所以这里按「每个形态至少有 1 个 offset」判，
        而不是按「必须有顶点 offset」判。
        """
        for name in ALL_PMX:
            rel = name + ".pmx"
            _data, parsed = self.parse_committed(rel)
            morphs = parsed.extra.get("morphs", [])
            self.assertTrue(morphs, rel)
            for morph in morphs:
                self.assertGreaterEqual(
                    morph["count"], 1,
                    "%s 的形态 %r 一个 offset 都没有（空壳）" % (rel, morph["name"]))
            for ref in parsed.refs:
                if ref.section == "morphs" and ref.field.endswith(".vertex"):
                    self.assertGreaterEqual(ref.value, 0, rel)
                    self.assertLess(ref.value, parsed.counts["vertices"],
                                    "%s 的 %s 顶点索引越界" % (rel, ref.label))

    def test_generator_malformed_width_samples_are_rejected(self):
        """生成器造的两份「宽度不一致」畸变样本，严格解析器同样必须拒。"""
        for rel in ("malformed/width-mismatch.pmx", "malformed/old-soft-body-width-bug.pmx"):
            path = os.path.join(COMMITTED, rel)
            if not os.path.isfile(path):
                self.skipTest("畸变样本还没落盘（先跑 generate_fixtures）")
            with open(path, "rb") as handle:
                data = handle.read()
            parsed = self.strict.parse(data, rel)
            self.assertFalse(parsed.ok, "%s 应当被严格解析器拒绝" % rel)


if __name__ == "__main__":
    unittest.main(verbosity=2)