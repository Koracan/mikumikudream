"""削过（票 05）：原来这里钉的是4 条英文句子断言（例如「physical world is not advanced」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。
第四刀（票 07）：删掉的 --substeps 越界拒绝与 test_15_timeline 的同一拒绝重复（那里判退出码与旗标名）；重新立的条件：substeps 的允许集合变成产品自报的一格读数。"""
import json
import math
import os
import subprocess
import unittest

import tmp_root

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
TMP = tmp_root.tmp_dir("t05-eval-seam")
NOT_ADVANCED = "eval.physics_not_advanced"


def run_mmdm(*args):
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def dump(tag, model, motion, start, end, *extra):
    os.makedirs(TMP, exist_ok=True)
    out = os.path.join(TMP, "seam-" + tag + ".jsonl")
    if os.path.exists(out):
        os.remove(out)
    args = ["dump_bones", "--model", model, "--output", out, "--start", str(start), "--end", str(end)]
    if motion:
        args += ["--motion", motion]
    args += list(extra)
    return run_mmdm(*args), out


def read_rows(path):
    rows = []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def by_key(rows):
    return {(row["frame"], row["idx"]): row for row in rows}


def translation(row):
    return (row["m"][3], row["m"][7], row["m"][11])


class DumpBonesPhysicsSeamTest(unittest.TestCase):
    maxDiff = None

    MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
    MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
    LAST = 60

    @classmethod
    def setUpClass(cls):
        cls.fk_proc, fk_path = dump("chain-fk", cls.MODEL, cls.MOTION, 0, cls.LAST)
        cls.phys_proc, phys_path = dump("chain-phys", cls.MODEL, cls.MOTION, 0, cls.LAST,
                                        "--profile", "stable", "--substeps", "2")
        if cls.fk_proc.returncode != 0 or cls.phys_proc.returncode != 0:
            raise AssertionError("dump_bones failed:\n%s\n%s" % (cls.fk_proc.stdout + cls.fk_proc.stderr,
                                                                cls.phys_proc.stdout + cls.phys_proc.stderr))
        cls.fk = by_key(read_rows(fk_path))
        cls.phys = by_key(read_rows(phys_path))

    def test_no_profile_keeps_the_fk_only_contract(self):
        out = self.fk_proc.stdout + self.fk_proc.stderr
        self.assertIn("[WARN] " + NOT_ADVANCED, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
