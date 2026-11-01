#!/usr/bin/env python3
"""新的判据模块：通道纪律从「登记册的对账」回到「写作时的检查」。

射程：fixtures/specs 下的规格文本与它写出的动作之间的那两条声明 —— vmd 那一行的 kind（model_motion /
camera_motion）与 measures（bone / morph / camera / light / ik）。判的是三样东西：generate_fixtures
--spec-dir ... --output-dir ... 的退出码、读数里那句「文件:行: 理由」、以及被拒时输出目录里没有产物。
另加一条正控：仓里那四份规格（一份模型动作、一份相机动作、一份带光照键的模型动作、一份手臂没有 IK 的样机）
仍然绿，且它们的字节由本模块那个不 import 产品代码的字节读者读出与声明相符的段（读到最后一位，不留下没被读到的尾巴）。

本票立的判据是三条，票面之外今天那两条也留在这里（相机动作没有一个相机键、模型动作的骨与形态都空）：
  1. 声明模型动作却带相机段：拒绝，理由说出那条实测事实 —— 非空相机段会让 MMD 读不到它后面的段；
  2. 声明相机动作却带骨键、形态键或 IK 键：拒绝；
  3. 声明要测某一段而内容里没有那一段：拒绝（读数点名它实际带着哪几段）。
词表是封闭的：kind 只认 manifest 的那两个词，measures 只认文件里那五个段名，写别的词当场拒绝并列出词表；
vmd 那一行必须把四格写全（kind 与 measures 没有默认值兜底）。没有任何豁免名单：不合自己声明的规格一份
产物都不留，历史上那 9 份「混了相机段」的负例已经提交、不再重造，也就不需要被登记。

它判不到的事：不判规格文本的措辞（唯一例外是读数点名的那一行行号，它判的是「指对了地方」，不是句子），
也不判字节里的字段值 —— 那是 test_232/233/234 的射程。写后复核与写入同源，也判不出「写侧把规格读错了」。

06 之后这条纪律落在哪一侧：落在写作时这一侧，而且只有这一侧。06 删掉那 41 份配方、把 default_spec_dir()
接成 --spec-dir 的默认值之后，新样机的字节仍然只在这里被判（解析之后、写第一个字节之前）；登记册那一侧
只剩「已提交的字节只登记不重造」这一件事：manifest 不再记录任何「已知违规」的名单，因为它守的是历史字节，
不是未来的写法。反过来说，这条纪律今天唯一能咬到的东西就是一份还没写出来的规格 —— 所以它的判据只能长在
「退出码 + 理由 + 没留下产物」这个形状上。

重新立的条件：声明从 vmd 那一行搬走（比如成为一条自己的记录），或者段名/类别那两个词表换了词，或者 06
之后算子不再接受 --spec-dir（那时正控那一半要换一条命令），这份账要跟着改。
票 15b 削过：「stop reading every segment behind it」这句理由（文件:行: 拒绝那一条留着）；「3 spec(s) read from」改成判读到的 spec 条数 == 声明表。重新立的条件：理由变成一格机读的成因。
"""
import os
import re
import shutil
import struct
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import operator_script_support  # noqa: E402
import tmp_root  # noqa: E402

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t235-channel-discipline")
SPECS = os.path.join(ROOT, "fixtures", "specs")

# 一份键写全了的相机键（camera_key 那一行必须写全：这是票 03 的规矩，本模块不改它）。
CAMERA_KEY = ("camera_key frame=0 distance=-25 position=(0,8,0) rotation=(0.1,0,0) fov=30 projection=0 "
              "curve_x=(20,20,107,107) curve_y=(20,20,107,107) curve_z=(20,20,107,107) "
              "curve_rotation=(20,20,107,107) curve_distance=(12,44,88,100) curve_fov=(20,20,107,107)")
BONE_KEY = 'bone_key bone_name="bone.block" frame=0'
MORPH_KEY = 'morph_key morph_name="morph.blink" frame=0 weight=1'
IK_KEY = "ik_key frame=0 visible=true"
IK_ENABLE = 'ik_enable bone="bone.arm-ik" enabled=true'

# 每份规格各自声明的段（骨、形态、相机、光照、IK），手抄自那几份文本：正控那一半拿它对着字节读。
DECLARED = {
    "one-bone-block": {"bone": 1, "morph": 0, "camera": 0, "light": 0, "ik": 0},
    "camera-track": {"bone": 0, "morph": 0, "camera": 3, "light": 0, "ik": 0},
    "all-sections": {"bone": 2, "morph": 2, "camera": 0, "light": 1, "ik": 2},
    "arms-without-ik": {"bone": 5, "morph": 0, "camera": 0, "light": 0, "ik": 1},
}


def run_specs(spec_dir, out_dir):
    proc = operator_script_support.run(MMDM, "generate_fixtures",
                                       {"spec-dir": spec_dir, "output-dir": out_dir})
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def scratch(name):
    path = os.path.join(WORK, name)
    shutil.rmtree(path, ignore_errors=True)
    return path


def spec_lines(name):
    with open(os.path.join(SPECS, name + ".spec"), encoding="utf-8") as handle:
        return handle.read().splitlines()


def line_of(lines, needle):
    """一条改过的规格里那行在第几行（1 起）：读数要指的那一行由构造这一段的人算，不由被测实现说。"""
    for number, line in enumerate(lines, start=1):
        if line.startswith(needle):
            return number
    return 0


def products(out_dir):
    if not os.path.isdir(out_dir):
        return []
    return sorted(name for name in os.listdir(out_dir) if name.endswith((".pmx", ".vmd")))


def read_vmd_sections(path):
    """独立字节读者：只数各段有几条键，并读到文件最后一位。不 import 产品代码。

    次序就是 VMD 的次序：骨（111 字节一条）、形态（23）、相机（61）、光照（28）、自阴影（1）、IK（4 + 1，
    后面跟一串 21 字节的开关）。
    """
    data = read_bytes(path)
    assert data[:25] == b"Vocaloid Motion Data 0002", "the signature of %s is not a VMD" % path
    off = 50
    counts = {}
    bone = struct.unpack_from("<i", data, off)[0]
    off += 4 + bone * 111
    morph = struct.unpack_from("<i", data, off)[0]
    off += 4 + morph * 23
    camera = struct.unpack_from("<i", data, off)[0]
    off += 4 + camera * 61
    light = struct.unpack_from("<i", data, off)[0]
    off += 4 + light * 28
    shadow = struct.unpack_from("<i", data, off)[0]
    off += 4 + shadow * 1
    ik = struct.unpack_from("<i", data, off)[0]
    off += 4
    for _ in range(ik):
        off += 4 + 1
        entries = struct.unpack_from("<i", data, off)[0]
        off += 4 + entries * 21
    assert off == len(data), "%s was not read to the last byte: %d of %d" % (path, off, len(data))
    counts.update({"bone": bone, "morph": morph, "camera": camera, "light": light, "ik": ik})
    return counts


def write_variant(scene, name, lines):
    """把改过的那一份规格放进一个临时规格目录：旁边两份不进来，读数与产物都只由这一份说。"""
    specs = os.path.join(scene, "specs")
    os.makedirs(specs, exist_ok=True)
    with open(os.path.join(specs, name + ".spec"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    return specs


class TheSpecsInTheRepositoryDeclareWhatTheyWriteTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.out = scratch("controls")
        cls.rc, cls.log = run_specs(SPECS, cls.out)

    def test_every_declared_control_is_green_and_each_writes_its_motion(self):
        self.assertEqual(0, self.rc, "the committed spec dir did not generate:\n%s" % self.log)
        read_counts = re.findall(r"(\d+) spec\(s\) read from", self.log)
        self.assertTrue(read_counts, "the reading does not count the specs it read:\n%s" % self.log)
        self.assertEqual(int(read_counts[-1]), len(DECLARED),
                         "the reading counted %s specs, the committed spec dir holds %d:\n%s"
                         % (read_counts[-1], len(DECLARED), self.log))
        for name in sorted(DECLARED):
            path = os.path.join(self.out, name + ".vmd")
            self.assertTrue(os.path.isfile(path), "the motion is missing: " + name + ".vmd")
            self.assertGreater(os.path.getsize(path), 0, "the motion is empty: " + name + ".vmd")

    def test_each_motion_carries_the_segments_its_line_declares(self):
        for name in sorted(DECLARED):
            counts = read_vmd_sections(os.path.join(self.out, name + ".vmd"))
            self.assertEqual(DECLARED[name], counts,
                             "%s.vmd does not carry the segments its own line declares" % name)
        # 模型动作带一条光照键是允许的（光照是模型动作自己的一段）：加一条键不使声明与内容不符，
        # 只有相机段与「挡在声明的段前面」才被拒。这一句是上面那张表读出来的事实，不是本模块的例外。
        self.assertEqual(1, DECLARED["all-sections"]["light"],
                         "the control that carries a light key in a model motion is gone; the reasoning above changed")


class AModelMotionMayNotCarryTheCameraSectionTest(unittest.TestCase):

    def test_the_rejection_names_the_line_and_the_measured_fact(self):
        lines = spec_lines("one-bone-block") + ["", CAMERA_KEY]
        seat = line_of(lines, "vmd ")
        self.assertNotEqual(0, seat, "the sample no longer declares a vmd record")
        scene = scratch("model-with-camera")
        specs = write_variant(scene, "model-with-camera", lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a model motion carrying a camera key came back green:\n%s" % log)
        self.assertIn("model-with-camera.spec:%d: vmd: declares itself a model motion (kind=model_motion) "
                      "yet carries the camera segment" % seat, log,
                      "the failure does not name the file, the line and the kind it declared:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")


class ACameraMotionMayNotCarryTheModelChannelsTest(unittest.TestCase):

    def camera_motion(self, extra):
        lines = [line for line in spec_lines("camera-track") if not line.startswith("camera_key ")]
        return lines + extra

    def test_a_bone_key_a_morph_key_and_an_ik_key_are_each_refused(self):
        for extra in ([BONE_KEY], [MORPH_KEY], [IK_KEY, IK_ENABLE]):
            with self.subTest(extra=extra[0].split(" ")[0]):
                lines = self.camera_motion(extra)
                seat = line_of(lines, "vmd ")
                scene = scratch("camera-with-" + extra[0].split(" ")[0])
                specs = write_variant(scene, "camera-with", lines)
                out = os.path.join(scene, "out")
                rc, log = run_specs(specs, out)
                self.assertEqual(1, rc, "a camera motion carrying a model channel came back green:\n%s" % log)
                self.assertIn("camera-with.spec:%d: vmd: declares itself a camera motion (kind=camera_motion) "
                              "yet carries the model channel" % seat, log,
                              "the failure does not name the file, the line and the kind it declared:\n%s" % log)
                self.assertEqual([], products(out),
                                 "a spec that failed its own declaration still left a product on disk")

    def test_a_camera_motion_without_a_single_camera_key_is_refused(self):
        # 一份动作都不带的相机动作：声明的那一类没有内容，而它也不能靠塞模型通道来「有内容」（上面那条拒）。
        lines = self.camera_motion([])
        seat = line_of(lines, "vmd ")
        scene = scratch("camera-without-camera")
        specs = write_variant(scene, "camera-without-camera", lines)
        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a camera motion with no camera key came back green:\n%s" % log)
        self.assertIn("camera-without-camera.spec:%d: vmd: declares itself a camera motion (kind=camera_motion), "
                      "but not one camera key" % seat, log,
                      "the failure does not say that the declared class has no content at all:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")


class ADeclaredSegmentMustBeInTheContentTest(unittest.TestCase):

    def test_a_declared_ik_segment_the_content_does_not_carry_is_refused(self):
        lines = [line.replace("measures=bone", "measures=ik") for line in spec_lines("one-bone-block")]
        seat = line_of(lines, "vmd ")
        self.assertNotEqual(0, seat, "the sample no longer declares a vmd record")
        scene = scratch("measures-ik")
        specs = write_variant(scene, "measures-ik", lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec measuring a segment its content does not carry came back green:\n%s" % log)
        self.assertIn("measures-ik.spec:%d: vmd: declares it measures the ik segment, but this motion carries "
                      "only the bone segment" % seat, log,
                      "the failure does not name the file, the line, the segment it declares and the ones it carries:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")

    def test_a_declared_segment_behind_a_light_segment_is_refused(self):
        lines = [line.replace("measures=bone", "measures=ik") for line in spec_lines("all-sections")]
        seat = line_of(lines, "vmd ")
        scene = scratch("measures-behind-light")
        specs = write_variant(scene, "measures-behind-light", lines)

        out = os.path.join(scene, "out")
        rc, log = run_specs(specs, out)
        self.assertEqual(1, rc, "a spec measuring a segment a light segment sits in front of came back "
                                "green:\n%s" % log)
        self.assertIn("measures-behind-light.spec:%d: vmd: declares it measures the ik segment, but a non-empty "
                      "light segment is in front of it" % seat, log,
                      "the failure does not name the segment that stands in the way:\n%s" % log)
        self.assertEqual([], products(out), "a spec that failed its own declaration still left a product on disk")


class TheDeclarationIsNotOptionalTest(unittest.TestCase):

    def test_a_vmd_line_without_kind_or_without_measures_is_refused(self):
        for field, needle in (("kind", " kind=model_motion"), ("measures", " measures=bone")):
            with self.subTest(field=field):
                lines = [line.replace(needle, "") for line in spec_lines("one-bone-block")]
                seat = line_of(lines, "vmd ")
                scene = scratch("no-" + field)
                specs = write_variant(scene, "no-" + field, lines)
                out = os.path.join(scene, "out")
                rc, log = run_specs(specs, out)
                self.assertEqual(1, rc, "a vmd line without %s came back green:\n%s" % (field, log))
                self.assertIn("no-%s.spec:%d: vmd: this record names every field of its table (nothing is "
                              "defaulted), missing: %s" % (field, seat, field), log,
                              "the failure does not name the file, the line and the field that is missing:\n%s" % log)
                self.assertEqual([], products(out),
                                 "a spec that failed its own declaration still left a product on disk")

    def test_an_unknown_word_is_refused_with_its_table(self):
        cases = (("kind", "kind=model_motion", "kind=model", "model_motion, camera_motion"),
                 ("measures", "measures=bone", "measures=eyes", "bone, morph, camera, light, ik"))
        for field, needle, replacement, table in cases:
            with self.subTest(field=field):
                lines = [line.replace(needle, replacement) for line in spec_lines("one-bone-block")]
                seat = line_of(lines, "vmd ")
                scene = scratch("unknown-" + field)
                specs = write_variant(scene, "unknown-" + field, lines)
                out = os.path.join(scene, "out")
                rc, log = run_specs(specs, out)
                self.assertEqual(1, rc, "an unknown %s word came back green:\n%s" % (field, log))
                self.assertIn("unknown-%s.spec:%d: vmd: %s: no such word: \"%s\" (this field takes: %s)"
                              % (field, seat, field, replacement.split("=")[1], table), log,
                              "the failure does not name the word and the table it was checked against:\n%s" % log)
                self.assertEqual([], products(out),
                                 "a spec that failed its own declaration still left a product on disk")


if __name__ == "__main__":
    unittest.main(verbosity=2)
