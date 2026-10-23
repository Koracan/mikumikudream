#!/usr/bin/env python3
"""削过（票 05）：原来这里钉的是3 条英文句子断言（例如「disagree on physics.profile_sha256」）；措辞不是产品面（PHILOSOPHY「判据只判事实」、test-disciplines §7/§8），删了的那一半，退出码与答案里的格子留下；产品若把这句话变成答案里的 code 格或标记，理由那一半可以重新立。

票 13：删了 5 条。compose 的自身复核与空 cwd 诱饵那一条各是「verify 绿」与「next-to-manifest 优先」的第二次判决（后者在 test_08_manifest 里有带诱饵的那一条）；compose 的确定性归 DeterminismCheckerTest 那一趟；两条上游拒绝（物理不一致、没有来源参数）与留下的 stale sha、缺失上游文件是同一件坏事。重新立的条件：compose 有一条自己的判据不再被这些覆盖。

第二轮（误咬表）：又删了 5 条（start_frame 键布局、params 的字符串值、与 08_manifest 重复的 cwd 那条、与 stale sha 同一件的缺上游、驱动脚本的步骤布局）。重新立的条件：compose 的 role 覆盖与路径规则之外还有一条自己的产品事实。"""
import json
import os
import shutil
import subprocess
import sys
import unittest

import tmp_root

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
TMP = tmp_root.tmp_dir("t08-e2e-test")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
MODEL = "single-body-drop.pmx"
MOTION = "single-body-drop.vmd"
START, END = 0, 30
SECTIONS = ["tool", "bullet", "conventions", "timeline", "physics", "inputs", "outputs", "operators"]


def run_mmdm(*argv, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=cwd or ROOT)


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(doc, handle, ensure_ascii=False, separators=(",", ":"))
        handle.write("\n")
    return path


def pipeline(out):
    bake_dir = os.path.join(out, "bake")
    os.makedirs(bake_dir, exist_ok=True)
    span = ["--start", str(START), "--end", str(END), "--profile", "stable", "--substeps", "2"]
    bake = run_mmdm("bake", "--model", os.path.join("assets", "fixtures", MODEL),
                    "--motion", os.path.join("assets", "fixtures", MOTION), "--output-dir", bake_dir, *span)
    assert bake.returncode == 0, bake.stdout + bake.stderr
    abc_manifest = os.path.join(out, "abc.manifest.json")
    abc = run_mmdm("export_abc", "--model", os.path.join("assets", "fixtures", MODEL),
                   "--motion", os.path.join("assets", "fixtures", MOTION),
                   "--output", os.path.join(out, "mesh.abc"), "--manifest", abc_manifest, *span)
    assert abc.returncode == 0, abc.stdout + abc.stderr
    composed = os.path.join(out, "manifest.json")
    compose = run_mmdm("report", "--compose", composed, "--from",
                       os.path.join(bake_dir, "manifest.json") + "," + abc_manifest, "--format", "json")
    assert compose.returncode == 0, compose.stdout + compose.stderr
    return os.path.join(bake_dir, "manifest.json"), abc_manifest, composed, compose


class EndToEndManifestTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = os.path.join(TMP, "e2e")
        if os.path.isdir(cls.out):
            shutil.rmtree(cls.out)
        os.makedirs(cls.out)
        cls.bake_manifest, cls.abc_manifest, cls.composed, cls.compose_proc = pipeline(cls.out)
        cls.manifest = read_json(cls.composed)
        cls.entries = cls.manifest["inputs"] + cls.manifest["outputs"]

    def test_every_plan_section_is_present(self):
        missing = [key for key in SECTIONS if key not in self.manifest]
        self.assertEqual(missing, [], missing)
        self.assertEqual(self.manifest["schema"], "mmdm.manifest/1")
        self.assertEqual(self.manifest["tool"]["name"], "MikuMikuDream")
        self.assertEqual(self.manifest["bullet"]["bt_bullet_version"], 276)

    def test_inputs_and_outputs_cover_the_whole_pipeline(self):
        roles = sorted(entry["role"] for entry in self.entries)
        self.assertIn("model", roles)
        self.assertIn("motion", roles)
        self.assertIn("baked_motion", roles, roles)
        self.assertIn("mesh_abc", roles, roles)
        self.assertEqual(roles.count("model"), 1, roles)
        self.assertEqual(roles.count("motion"), 1, roles)

    def test_every_path_is_relative_to_the_manifest_directory(self):
        base = os.path.dirname(self.composed)
        for entry in self.entries:
            self.assertFalse(os.path.isabs(entry["path"]), entry)
            self.assertNotIn("\\", entry["path"], entry)
            self.assertTrue(os.path.isfile(os.path.join(base, entry["path"])), entry)

class ComposeFailureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = os.path.join(TMP, "failures")
        if os.path.isdir(cls.out):
            shutil.rmtree(cls.out)
        os.makedirs(cls.out)
        cls.bake_manifest, cls.abc_manifest, _, _ = pipeline(cls.out)
        cls.original = read_json(cls.bake_manifest)

    def tampered(self, name, mutate):
        doc = json.loads(json.dumps(self.original))
        mutate(doc)
        return write_json(os.path.join(os.path.dirname(self.bake_manifest), name), doc)

    def compose(self, source, out_name):
        target = os.path.join(self.out, out_name)
        proc = run_mmdm("report", "--compose", target, "--from", source)
        return proc, target

    def test_stale_sha_in_an_upstream_is_rejected(self):
        bad = self.tampered("bad-sha.json", lambda doc: doc["outputs"][0].__setitem__("sha256", "a" * 64))
        proc, target = self.compose(self.bake_manifest + "," + bad, "composed-bad-sha.json")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertIn("aaaa", proc.stderr or proc.stdout)
        self.assertFalse(os.path.exists(target))

if __name__ == "__main__":
    unittest.main()
