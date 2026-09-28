# -*- coding: utf-8 -*-
"""票 21：`eval_probe` 的自检必须**在全部样机上都跑到**，而且每条都 OK。

为什么需要这个模块（票 21 的病根）：「skin() bind snapshot equals the live rest data」这条自检在
`single-leg-ik` 上长期**红**（`max|delta|=1.49011612e-08`），但消费它的
`tests/test_11_rest_vs_pose.py` 只对 `chain-hang` 跑 `eval_probe`，而那条在 chain-hang 上恰好是 0
⇒ 全量测试一直绿、这条红**没人看得见**。一条「没人跑到的守卫」与「没有守卫」在证据价值上等价。

本模块的判据：
  * 样机集合从 `assets/fixtures/manifest.json` 取（**不写死清单**）—— 清单里新增一个 pmx，
    它自动进入覆盖；
  * 每个 pmx 都跑一遍 `eval_probe`（同名 .vmd 存在就当动作给它），逐条读它自己报告的 check 列表；
  * **每条 check 都必须 ok**，唯一的例外是下面 `KNOWN_RED` 里**登记在案**的红 ——
    登记表同时钉住两个方向：新出现的红 ⇒ 失败；登记过的红**修好之后没删登记** ⇒ 也失败
    （否则登记表会慢慢变成一张「永远不用再看」的清单，那正是本票要消灭的东西）。

★ 反证（这条守卫会失败吗）★
修好之后手工做过一次：把 `SkeletonEvaluator::evaluate()` 抓 bind 快照的那一行改成
`std::nextafter(origin.y, +inf)`（**恰好 1 ulp**）⇒ `single-leg-ik` 的 bind 快照与「当场读 origin」
相差 1 ulp ⇒ 本模块红（点名 fixture / 期望 / 实际）；把那一行改回来 + `touch` + 重建 ⇒ 绿。
三次原始输出在票面 `.scratch/gui-motion-editing/issues/21-*.md` 的 Comments 里。
"""
import json
import os
import subprocess
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(REPO_ROOT, "build", "mmdm.exe")
FIXTURES = os.path.join(REPO_ROOT, "assets", "fixtures")
MANIFEST = os.path.join(FIXTURES, "manifest.json")
TMP = os.path.join(os.path.dirname(os.path.abspath(MMDM)), "test-tmp")
FRAMES = 30
SUBSTEPS = 2
# 清单里 kind=pmx 的条目少于这个数就说明「读清单」这条路坏掉了（空集合会让「每条都 OK」真空成立）。
MIN_FIXTURES = 10

# 登记在案的**红**（不是「放宽断言」：新红会失败，修好后不删登记也会失败）。
# key = (样机文件名, eval_probe 那条 check 的**全名**)，value = 为什么红 / **欠谁的票**。
KNOWN_RED = {
    ("deform-after-physics.pmx", "mode-1/2 results reach the evaluation in the same frame"):
        "票 21 跑全样机时**新暴露**的第二条长期红（实测 max|eval world position - physics position| = 1.07703296，"
        "physics-driven bones=2）：它对「模式 2（物理演算 + ボーン位置合わせ）+ deform_after_physics（0x1000）」"
        "的写回语义下手，**不在票 21 的边界内**（票 21 只管 rest/bind 世界矩阵那两条路）。修它等于改被测行为"
        "去迁就断言（票 21 §6 明令停手），所以票 21 只把它**看得见**。"
        "★ **欠 `票 30`**（`.scratch/gui-motion-editing/issues/30-deform-after-physics-frame-order.md`，"
        "归 C5 族；tech lead 2026-09-28 裁决开票）：**票 30 修好之后必须把这条登记删掉** —— 本表是**双向**钉的"
        "（新出现的红会失败、登记过的红变绿也会失败），所以删它不会静默、留着也不会腐烂。",
}


def run_mmdm(*args):
    os.makedirs(TMP, exist_ok=True)
    return subprocess.run([MMDM, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=TMP,
                          encoding="utf-8", errors="replace")


def manifest_models():
    """清单里的 pmx 条目（相对仓库根的路径，按清单顺序）。**不写死任何样机名**。"""
    with open(MANIFEST, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    return [entry["path"] for entry in manifest["fixtures"] if entry["kind"] == "pmx"]


def motion_for(model_path):
    """同名 .vmd（存在才是动作）：`single-leg-ik.pmx` -> `single-leg-ik.vmd`。"""
    candidate = os.path.splitext(model_path)[0] + ".vmd"
    return candidate if os.path.exists(candidate) else None


def probe(name, model, motion, extra=()):
    out = os.path.join(TMP, "t21-everywhere-" + name + ".json")
    if os.path.exists(out):
        os.remove(out)
    args = ["eval_probe", "--model", model, "--frames", str(FRAMES), "--substeps", str(SUBSTEPS), "--output", out]
    if motion:
        args += ["--motion", motion]
    args += list(extra)
    proc = run_mmdm(*args)
    report = None
    if os.path.exists(out):
        with open(out, "r", encoding="utf-8") as handle:
            report = json.load(handle)
    return proc, report


class EvalProbeRunsEverywhereTest(unittest.TestCase):
    """`eval_probe` 的自检在**每个**样机上都跑到，且每条都 OK（例外只有 KNOWN_RED）。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = []                    # [(basename, model, motion, proc, report)]
        for rel in manifest_models():
            model = os.path.join(REPO_ROOT, rel)
            basename = os.path.basename(model)
            motion = motion_for(model)
            proc, report = probe(os.path.splitext(basename)[0], model, motion)
            cls.rows.append((basename, model, motion, proc, report))
        covered = sum(1 for _b, _m, _v, _p, r in cls.rows if r is not None)
        total = sum(len(r["checks"]) for _b, _m, _v, _p, r in cls.rows if r is not None)
        red = sum(1 for _b, _m, _v, _p, r in cls.rows if r is not None for c in r["checks"] if not c["ok"])
        print("[INFO] eval_probe 自检普查：清单里 %d 个 pmx，出报告的 %d 个，逐机 check 合计 %d 条，"
              "其中红 %d 条（登记在案 %d 条）"
              % (len(cls.rows), covered, total, red, len(KNOWN_RED)))
        for basename, _model, motion, proc, report in cls.rows:
            if report is None:
                print("[INFO]   %-28s 没有 JSON 报告 rc=%s" % (basename, proc.returncode))
                continue
            checks = report["checks"]
            bad = [check["name"] for check in checks if not check["ok"]]
            print("[INFO]   %-28s motion=%-4s checks=%d ok=%d 红=%s"
                  % (basename, "yes" if motion else "none", len(checks), len(checks) - len(bad),
                     ",".join(bad) if bad else "(无)"))

    def test_the_manifest_actually_lists_models(self):
        """正控：清单读得到、样机在磁盘上、数量不塌。空集合会让下面两条**真空**变绿。"""
        self.assertGreaterEqual(len(self.rows), MIN_FIXTURES,
                                "manifest.json 里的 pmx 条目太少（%d）：'每条自检都 OK' 会变成一句空话" % len(self.rows))
        for basename, model, _motion, _proc, _report in self.rows:
            self.assertTrue(os.path.exists(model), "清单里的样机不在磁盘上：%s" % model)
            self.assertTrue(basename.endswith(".pmx"), basename)

    def test_every_fixture_produced_a_report(self):
        """每个样机都必须跑出报告（JSON 只在算子跑到最后才写），且报告的 check 数与 stdout 一致。"""
        for basename, _model, _motion, proc, report in self.rows:
            self.assertIsNotNone(report, "%s：eval_probe 没有写报告 rc=%s\n%s\n%s"
                                 % (basename, proc.returncode, proc.stdout, proc.stderr))
            checks = report["checks"]
            self.assertGreaterEqual(len(checks), 8, "%s 只有 %d 条自检" % (basename, len(checks)))
            # stdout 必须逐条出现（人对日志的读数与 JSON 是同一份判定）。
            for check in checks:
                marker = "[OK] " if check["ok"] else "[FAIL] "   # log_line() 的形态：【marker】+名称+: +详情
                self.assertIn(marker + check["name"], proc.stdout, "%s：stdout 里看不到 %s"
                              % (basename, check["name"]))
            self.assertEqual(report["ok"], all(check["ok"] for check in checks), basename)

    def test_every_check_is_ok_or_registered_as_known_red(self):
        """主断言：**每条自检都 OK**；红的只允许是 KNOWN_RED 里登记过的那几条，且必须真的还在红。"""
        unexpected = []
        fixed = []
        for basename, _model, _motion, proc, report in self.rows:
            self.assertIsNotNone(report, "%s：没有报告" % basename)
            for check in report["checks"]:
                key = (basename, check["name"])
                if check["ok"]:
                    if key in KNOWN_RED:
                        fixed.append("%s :: %s" % key)
                    continue
                if key not in KNOWN_RED:
                    unexpected.append("%s :: %s（%s）rc=%s" % (key[0], key[1], check["detail"], proc.returncode))
        self.assertEqual(unexpected, [], "eval_probe 出现了**没有登记**的自检红：\n  " + "\n  ".join(unexpected))
        self.assertEqual(fixed, [], "登记在 KNOWN_RED 里的红已经修好了，请把登记删掉（否则登记表会烂成一张"
                                    "『不用再看』的清单）：\n  " + "\n  ".join(fixed))
        for key, reason in KNOWN_RED.items():
            self.assertTrue(any(basename == key[0] and any(c["name"] == key[1] for c in (report["checks"] if report else []))
                                for basename, _m, _v, _p, report in self.rows),
                            "KNOWN_RED 里的 %s :: %s 在清单里找不到对应样机/自检（登记表过期了）：%s"
                            % (key[0], key[1], reason[:60]))

    def test_single_leg_ik_bind_snapshot_is_bit_identical(self):
        """票 21 的收敛验收：`single-leg-ik` 的 bind 快照与当场读 origin **逐位**相同（0，不是 1e-8）。

        收敛前这里是 1.49011612e-08（worst_vertex=1）：eval_probe 的 rest 世界矩阵走「沿骨链累加
        fl(fl(origin - parent_origin) + parent_t)」，而 skin() 的 bind 快照直接读绝对 origin。
        两条路现在都调用 `bind_world_matrices()`（skinning.h），所以这里必须是**逐位 0**。
        """
        row = [row for row in self.rows if row[0] == "single-leg-ik.pmx"]
        self.assertEqual(len(row), 1, "manifest.json 里没有 single-leg-ik.pmx：本票的验收对象不见了")
        _basename, _model, _motion, proc, report = row[0]
        self.assertIsNotNone(report, proc.stdout + proc.stderr)
        snapshot = report["bind_snapshot"]
        self.assertTrue(snapshot["checked"], snapshot)
        self.assertEqual(snapshot["max_vertex_delta"], 0.0, snapshot)
        self.assertEqual(snapshot["worst_vertex"], -1, snapshot)
        # 原始输出（票面要贴的就是这一行）。
        self.assertIn("[OK] skin() bind snapshot equals the live rest data: checked=yes vertices=24 "
                      "max|delta|=0 worst_vertex=-1", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
