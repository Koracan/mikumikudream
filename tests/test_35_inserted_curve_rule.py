#!/usr/bin/env python3
import os
import struct
import subprocess
import sys
import unittest

import tmp_root

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
WORK = tmp_root.tmp_dir("t35-curve-rule")

FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = os.path.join(FIXTURES, "content-rich.pmx")
SOURCE = os.path.join(FIXTURES, "content-rich.vmd")

DEFAULT_CURVES = ((20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107), (20, 20, 107, 107))


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def run_mmdm(*args):
    return subprocess.run([MMDM] + [str(a) for a in args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def ensure_work():
    os.makedirs(WORK, exist_ok=True)
    return WORK


def bone_records(blob):
    count = struct.unpack_from("<i", blob, 50)[0]
    out = []
    for index in range(count):
        offset = 54 + index * 111
        rec = blob[offset:offset + 111]
        out.append((rec[:15].split(b"\x00", 1)[0].decode("cp932", "replace"),
                    struct.unpack_from("<I", rec, 15)[0], rec, offset))
    return out


def record_curves(rec):
    blk = rec[47:111]
    return tuple(tuple(blk[c * 16:c * 16 + 16][k] for k in (0, 4, 8, 12)) for c in range(4))


def canonical_curve_block(curves):
    (xx1, xy1, xx2, xy2), (yx1, yy1, yx2, yy2), (zx1, zy1, zx2, zy2), (rx1, ry1, rx2, ry2) = curves
    rows = [[xx1, yx1, 0, 0, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2],
            [yx1, zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0],
            [zx1, rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0],
            [rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0]]
    return bytes(v for row in rows for v in row)


# 删掉的判据（原来在 src/eval 的四份文件里数记号：inserted_key_curves() 调了几次、默认曲线字面量
# 20,20,107,107 出现在哪几份、旧的内联写法有没有被抄回来）。它判不了什么：谁调了哪个函数、哪个字面量写
# 在哪份文件里，是源码文本的形状，判据不许读源码）。它原来拦的那件事——两个调用点各算一份插入
# 曲线、于是同一个键拿到两条曲线——由下面这条用例判：折叠与编辑各产出一份 VMD，同一个键的插值块按字节
# 逐位比，两者不同即红并点名是哪一条。
class BothCallSitesAgreeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE
        cls.model = MODEL
        cls.blob = read_bytes(cls.source)
        cls.records = bone_records(cls.blob)
        cls.bone = "左腕"
        cls.frame = 10
        cls.right_frame = 50
        cls.left_frame = 0

    def curves_at(self, name, frame):
        for rec_name, rec_frame, rec, _offset in self.records:
            if rec_name == name and rec_frame == frame:
                return record_curves(rec)
        raise AssertionError("the source file has no %s@%d" % (name, frame))

    def test_the_pins_are_not_vacuous(self):
        right = self.curves_at(self.bone, self.right_frame)
        left = self.curves_at(self.bone, self.left_frame)
        self.assertNotEqual(right, left, "the curves of 左腕@%d and 左腕@%d are identical => the criterion is vacuous" % (self.right_frame, self.left_frame))
        self.assertNotEqual(right, DEFAULT_CURVES, "the curve of 左腕@%d is just the default => the criterion is vacuous" % self.right_frame)
        print("T35 AGREE: 左腕@%d curves=%s (left=%s default=%s)"
              % (self.right_frame, right, left, DEFAULT_CURVES))

    def fold_arm_chain(self):
        work = ensure_work()
        graph = os.path.join(work, "arm.ikgraph")
        output = os.path.join(work, "arm.collapse.vmd")
        converted = run_mmdm("fk_to_ik", "--model", self.model, "--chain", "左腕,左ひじ", "--end", "左手首",
                             "--bindings", graph)
        self.assertEqual(converted.returncode, 0, converted.stdout + converted.stderr)
        #   整段都抓 = 控制器（这条链的末端骨）在每一帧上都有一个键；抓这一步写自己的文件。
        keyed = os.path.join(work, "arm.keyed.vmd")
        marked = run_mmdm("ik_takeover", "--model", self.model, "--bindings", graph,
                          "--motion", self.source, "--frames", "all", "--output", keyed)
        self.assertEqual(marked.returncode, 0, marked.stdout + marked.stderr)
        proc = run_mmdm("collapse", "--model", self.model, "--motion", keyed, "--bindings", graph,
                        "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def edit_one_key(self):
        work = ensure_work()
        output = os.path.join(work, "edit.vmd")
        if os.path.exists(output):
            os.remove(output)
        proc = run_mmdm("motion_set_key", "--model", self.model, "--motion", self.source,
                        "--bone", self.bone, "--frame", str(self.frame),
                        "--translation", "0,0,0", "--rotation", "0,0,0.25881905,0.96592583",
                        "--output", output)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return output, proc

    def test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves(self):
        folded, fold_proc = self.fold_arm_chain()
        edited, edit_proc = self.edit_one_key()
        expected = canonical_curve_block(self.curves_at(self.bone, self.right_frame))

        fold_rec = [r for r in bone_records(read_bytes(folded)) if r[0] == self.bone and r[1] == self.frame]
        edit_rec = [r for r in bone_records(read_bytes(edited)) if r[0] == self.bone and r[1] == self.frame]
        self.assertEqual(len(fold_rec), 1, "左腕@%d is not a single record in the fold product" % self.frame)
        self.assertEqual(len(edit_rec), 1, "左腕@%d is not a single record in the edit product" % self.frame)
        source_keys = {(n, f) for n, f, _r, _o in self.records}
        self.assertNotIn((self.bone, self.frame), source_keys, "the source file already holds 左腕@%d => this is not a 'newly inserted' key" % self.frame)

        fold_block = fold_rec[0][2][47:111]
        edit_block = edit_rec[0][2][47:111]
        print("T35 AGREE: fold block =%s" % fold_block.hex())
        print("T35 AGREE: edit block =%s" % edit_block.hex())
        print("T35 AGREE: expected   =%s (right neighbour 左腕@%d)" % (expected.hex(), self.right_frame))
        self.assertEqual(fold_block, expected,
                         "the curve inserted by the fold is not the right neighbour's (左腕@%d):\n%s" % (self.right_frame, fold_proc.stdout[-400:]))
        self.assertEqual(edit_block, expected,
                         "the curve inserted by the edit is not the right neighbour's (左腕@%d): %s" % (self.right_frame, edit_proc.stdout[-400:]))
        self.assertEqual(fold_block, edit_block,
                         "the two call sites wrote different curves for the same key => the one-single-implementation gap is back")
        print("T35 AGREE: the two call sites (fold / edit) wrote byte-for-byte identical curves for 左腕@%d " % self.frame)


if __name__ == "__main__":
    unittest.main(verbosity=2)
