#!/usr/bin/env python3
"""射程：assets/oracle/*/provenance.json 里记下的 model[..].sha256 / motion.sha256，与 assets/fixtures
下那 8 份被真值消费过的样机的字节。这 8 份是历史事实——真值是在这些字节上采的，重造一份就是换了一个
事实，只能靠一条新的 provenance 记账，不许用同名文件覆盖。本模块自己说出覆盖面：登记的样机少一份是红，
多出一份没人点名的也是红（新的真值采集要有人在这里加一行），所以它不会静默缩水。它不跑 exe、不读 src/、
不重造任何样机：把 MMDM_EXE 指向一个不存在的路径，这个模块照样全绿。重新立的条件：真值不再从
assets/fixtures 的样机上采（对账的右边换成别处的拷贝）。

票 14（文本 / i18n）：删了红里那句 historical fact；红要点名被翻的那一份、且不点名别的样机，仍在判。
重新立的条件：记账把「为什么这些字节不能动」报成一格。"""
# SELF-TEST-MODULE: assets/oracle/*/provenance.json -- the committed fixture bytes those shas pin
import os
import shutil
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import oracle_common as oc  # noqa: E402

import tmp_root

ORACLE = oc.oracle_dir()
FIXTURES = oc.fixtures_dir()
WORK = tmp_root.tmp_dir("t02-fixture-provenance")

#: 被真值消费过的 8 份样机。多一行 / 少一行都要有人读过它：这是覆盖面的唯一一处声明。
GROUND_TRUTH_FIXTURES = (
    "append-translate.pmx",
    "append-translate.vmd",
    "ik-toggle-off-nocam.vmd",
    "ik-toggle-on-nocam.vmd",
    "sdef-skin.pmx",
    "sdef-skin.vmd",
    "single-leg-ik.pmx",
    "two-key-attribution.vmd",
)

MODEL_KINDS = ("model", "models")
MOTION_KINDS = ("motion", "motions")


def recorded_pins(oracle_root=None):
    """{样机文件名: [(哪一份 provenance 的目录名, model/motion..., 记下的 sha256), ...]}。

    「记录在哪」只有 oracle_common.provenance_pins 一份实现，这里只按文件名归拢。
    """
    pins = {}
    for path in oc.iter_provenance_files(oracle_root or ORACLE):
        run = os.path.basename(os.path.dirname(path))
        for kind, raw_path, sha in oc.provenance_pins(oc.load_json(path)):
            name = os.path.basename(str(raw_path).replace("\\", "/"))
            pins.setdefault(name, []).append((run, kind, sha))
    return pins


def reconciliation_problems(fixtures_root=None, oracle_root=None):
    """这 8 份样机的对账读数：provenance 记下的 sha256 必须等于仓里那份样机的字节。"""
    fixtures_root = fixtures_root or FIXTURES
    pins = recorded_pins(oracle_root)
    problems = []
    for name in GROUND_TRUTH_FIXTURES:
        records = pins.get(name, [])
        if not records:
            problems.append("%s: not one provenance under assets/oracle records this sample -- the ground truth "
                            "consumed it, so its bytes are a historical fact and a lost record is a lost fact"
                            % name)
            continue
        target = os.path.join(fixtures_root, name)
        if not os.path.isfile(target):
            problems.append("%s: the sample itself is not in the fixtures directory (%s)" % (name, target))
            continue
        actual = oc.sha256_of(target)
        for run, kind, sha in records:
            if not sha:
                problems.append("%s: the %s record of assets/oracle/%s/provenance.json carries no sha256"
                                % (name, kind, run))
            elif sha != actual:
                problems.append("%s: the %s.sha256 recorded by assets/oracle/%s/provenance.json is %s, the "
                                "committed bytes are %s -- these bytes are a historical fact (the ground truth "
                                "was collected from them): never regenerated, never hand-edited; collecting "
                                "again means a new provenance, not new bytes under the old name"
                                % (name, kind, run, sha, actual))
    return problems


def fixture_copy(target_root):
    """把 assets/fixtures 的样本原样拷一份；对账的右边换到这份拷贝上，判的人就知道读数从哪来。"""
    shutil.rmtree(target_root, ignore_errors=True)
    os.makedirs(target_root)
    for name in sorted(os.listdir(FIXTURES)):
        source = os.path.join(FIXTURES, name)
        if os.path.isfile(source):
            shutil.copyfile(source, os.path.join(target_root, name))
    return target_root


class GroundTruthFixtureCoverageTest(unittest.TestCase):
    """射程：assets/oracle 下每一份 provenance.json 的 model/motion 段指向哪些样机，以及这张名单里的 8 份
    还都在记录里。少一份就红（静默缩水）；名单本身被谁悄悄删掉一行，由下面那个数目钉住。assets/oracle
    还记着别的样机（chain-hang、single-body-drop、single-joint-pendulum、single-leg-ik.vmd）：它们由
    「每一条记账都必须落到仓里那份字节」那条判（test_13_oracle_samples），不在这里重判一遍。重新立的
    条件：真值采集不再把 model/motion 的 sha256 记进 provenance。"""

    def test_each_of_the_eight_is_still_recorded(self):
        self.assertEqual(8, len(GROUND_TRUTH_FIXTURES),
                         "the coverage of this criterion is eight named samples: if that number has to change, say "
                         "why first (a sample really collected), then change this line and the list together")
        pins = recorded_pins()
        lost = sorted(set(GROUND_TRUTH_FIXTURES) - set(pins))
        self.assertEqual([], lost,
                         "these samples are consumed by the ground truth, yet no provenance under assets/oracle "
                         "records them any more: " + ", ".join(lost)
                         + " -- a lost record is a lost fact; never delete it, re-collect and record a new one")
        records = sum(len(pins[name]) for name in GROUND_TRUTH_FIXTURES)
        print("[INFO] ground-truth coverage: %d named samples in %d provenance records, from %s"
              % (len(GROUND_TRUTH_FIXTURES), records,
                 ", ".join(sorted({run for name in GROUND_TRUTH_FIXTURES for run, _kind, _sha in pins[name]}))))

    def test_each_record_names_the_kind_the_sample_suffix_carries(self):
        for name, records in sorted(recorded_pins().items()):
            kinds = MODEL_KINDS if name.endswith(".pmx") else MOTION_KINDS
            for run, kind, _sha in records:
                self.assertIn(kind, kinds,
                              "assets/oracle/%s/provenance.json records %s under %r, but a %s is a %s: the input "
                              "accounting points the wrong way round"
                              % (run, name, kind, name, kinds[0]))


class GroundTruthFixtureBytesTest(unittest.TestCase):
    """射程：那 8 份样机的已提交字节，逐一对着记账里的 sha256。它只读 assets/ 下的两处（provenance 与
    字节），不跑 exe、不读 src/、不重造样机。重新立的条件：真值不再从这些字节上采。"""

    def test_every_recorded_sha256_is_the_committed_bytes(self):
        problems = reconciliation_problems()
        self.assertEqual([], problems,
                         "the ground truth was collected from other bytes than the ones in the repository:\n  "
                         + "\n  ".join(problems))
        pins = recorded_pins()
        records = sum(len(pins[name]) for name in GROUND_TRUTH_FIXTURES)
        self.assertGreaterEqual(records, len(GROUND_TRUTH_FIXTURES),
                                "the reconciliation judged fewer records than samples => it idles")
        print("[INFO] ground-truth bytes: %d samples, %d records, every recorded sha256 equals the committed bytes"
              % (len(GROUND_TRUTH_FIXTURES), records))


class GroundTruthFixtureCounterEvidenceTest(unittest.TestCase):
    """射程：同一条对账函数在一份临时拷贝上的读数 —— 逐字节相同的拷贝必须干净，翻转一个字节必须红，
    并且红里点名被翻的那一份。没有这一条，上面的绿只说明对账函数跑完了。"""

    def _copy(self):
        return fixture_copy(os.path.join(WORK, "copy"))

    def test_a_byte_for_byte_copy_reconciles_clean(self):
        self.assertEqual([], reconciliation_problems(self._copy()),
                         "precondition: an untouched copy of assets/fixtures has to reconcile clean")

    def test_one_flipped_byte_makes_the_reconciliation_red_and_names_the_sample(self):
        for name, offset in (("sdef-skin.vmd", 20), ("single-leg-ik.pmx", 30)):
            copy = self._copy()
            target = os.path.join(copy, name)
            with open(target, "rb") as handle:
                blob = bytearray(handle.read())
            self.assertGreater(len(blob), offset, "the sample is too short to flip byte %d: %s" % (offset, name))
            blob[offset] ^= 0x01
            with open(target, "wb") as handle:
                handle.write(blob)
            problems = reconciliation_problems(copy)
            self.assertTrue(problems, "%s had one byte flipped yet the reconciliation stayed green => this pin is "
                                      "worthless" % name)
            joined = " ".join(problems)
            self.assertIn(name, joined, "the red must name the sample whose bytes were flipped: " + joined)
            for other in GROUND_TRUTH_FIXTURES:
                if other != name:
                    self.assertNotIn(other, joined,
                                     "%s was not touched, yet the red names it: " % other + joined)
            print("[INFO] flipped one byte of %s in a copy -> %d red record(s); the repository bytes are untouched"
                  % (name, len(problems)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
