#!/usr/bin/env python3
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GUARD = os.path.join(ROOT, "tools", "check_recorded_bytes_eol.py")


def load_guard():
    spec = importlib.util.spec_from_file_location("recorded_bytes_guard_under_test", GUARD)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TREE = {
    "assets/oracle/.gitattributes": "* text eol=lf\n",
    "assets/oracle/sample/oracle.jsonl": "{}\n",
    "assets/oracle/sample/provenance.json": "{}\n",
    "licenses/.gitattributes": "* text eol=lf\n",
    "licenses/Qt-GPL-3.0.txt": "GPL\n",
    "profiles/.gitattributes": "stable.json text eol=crlf\n",
    "profiles/stable.json": "{}\n",
    "scripts/.gitattributes": "mmd_oracle_collect.py text eol=crlf\n",
    "scripts/mmd_oracle_collect.py": "# collector\n",
    "tools/.gitattributes": "*.bat text eol=crlf\nsaba_harness/** text eol=crlf\n",
    "tools/counter.bat": "@echo off\n",
    "tools/saba_harness/saba_dump.cpp": "int main() {}\n",
    "assets/fixtures/.gitattributes": "*.pmx binary\nmanifest.json text eol=lf\n",
    "assets/fixtures/manifest.json": "{}\n",
    "assets/fixtures/sample.pmx": "\x00binary",
    "third_party/x/.gitattributes": "* -text\n",
    "third_party/x/LICENSE.txt": "license\n",
}


class RecordedBytesEolTest(unittest.TestCase):
    def setUp(self):
        self.guard = load_guard()
        self._saved_recorded = list(self.guard.RECORDED)
        self._tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._tmp.name, "tree")
        os.makedirs(self.root)
        for rel, text in TREE.items():
            path = os.path.join(self.root, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as handle:
                handle.write(text.encode("utf-8"))
        subprocess.run(["git", "-C", self.root, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.root, "-c", "core.autocrlf=false", "add", "-A"], check=True)
        tracked = self.guard.tracked_files(self.root)
        self.guard.RECORDED = [entry for entry in self._saved_recorded
                               if any(self.guard.matches(entry["pattern"], path) for path in tracked)]

    def tearDown(self):
        self.guard.RECORDED = self._saved_recorded
        self._tmp.cleanup()

    def _write(self, rel, text):
        path = os.path.join(self.root, rel.replace("/", os.sep))
        with open(path, "wb") as handle:
            handle.write(text.encode("utf-8"))
        subprocess.run(["git", "-C", self.root, "-c", "core.autocrlf=false", "add", "-A"], check=True)

    def _entry(self, pattern):
        return next(entry for entry in self.guard.RECORDED if entry["pattern"] == pattern)

    def test_i_the_real_tree_is_green_and_the_table_is_not_empty(self):
        bad, table = self.guard.problems(ROOT)
        self.assertEqual([], bad, "真树上就该绿：\n" + "\n".join(bad))
        for needle in ("scripts/mmd_oracle_collect.py", "profiles/stable.json",
                       "tools/saba_harness/saba_dump.cpp", "tools/test.bat"):
            self.assertIn(needle, table, "命中表里少了被钉的对象：%s" % needle)
        self.assertTrue(any(path.startswith("assets/oracle/") and path.endswith("oracle.jsonl")
                            for path in table), "命中表里少了 oracle 资产")

    def test_the_small_tree_is_green_before_injection(self):
        bad, _table = self.guard.problems(self.root)
        self.assertEqual([], bad, "小树正控不成立：\n" + "\n".join(bad))

    def test_ii_dropping_the_rule_reds_and_names_the_paths(self):
        self._write("assets/oracle/.gitattributes", "# 规则被抽掉了\n")
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "规则抽掉了却没红")
        joined = "\n".join(bad)
        self.assertIn("assets/oracle/sample/oracle.jsonl", joined, "红的话必须点名具体路径：\n" + joined)
        self.assertIn("assets/oracle/sample/provenance.json", joined, joined)
        self.assertIn("没有确定行尾", joined, joined)
        self.assertIn("text eol=lf", joined, "红的话要告诉它该加哪种规则：\n" + joined)

    def test_ii_b_text_without_eol_is_red_too(self):
        self._write("assets/oracle/.gitattributes", "* text\n")
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("规则不完整", joined, "只写 text 应该判红：\n" + joined)
        self.assertIn("text eol=lf", joined, joined)

    def test_iii_a_stale_entry_reds(self):
        self.guard.RECORDED = list(self.guard.RECORDED) + [
            dict(pattern="assets/nowhere/**", expect="lf", why="注入的陈旧条目")]
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("[STALE]", joined, "陈旧条目应该判红：\n" + joined)
        self.assertIn("assets/nowhere/**", joined, joined)

    def test_iv_a_changed_expectation_reds(self):
        self._entry("profiles/stable.json")["expect"] = "lf"
        bad, _table = self.guard.problems(self.root)
        joined = "\n".join(bad)
        self.assertIn("profiles/stable.json", joined, joined)
        self.assertIn("规则与清单不符", joined, joined)

    def test_v_an_empty_list_reds(self):
        self.guard.RECORDED = []
        bad, _table = self.guard.problems(self.root)
        self.assertTrue(bad, "空清单居然绿了")
        self.assertIn("清单是空的", "\n".join(bad))

    def test_vi_the_recorded_profile_carries_the_new_field_set_with_crlf(self):
        """重锚：被记账的那份 profile 在格式升版里长了（schema/version 升到 /2，加了 preroll 两段长度），
        所以它被记账的字节换了 —— 而 manifest 的 physics.profile_sha256 记的就是这份**检出字节**。
        行尾规则必须仍然落在它身上：规则一丢，同一份内容在不同 core.autocrlf 下检出的字节不同，
        记账的 sha 就随机器变。这条把「字段集长大了，但记账的仍是**新字段集**的字节」钉住。
        规则机制本身的红/绿路径由上面那几条注入用例（抽掉规则 / 改期望值 / 空清单）承担。"""
        path = os.path.join(ROOT, "profiles", "stable.json")
        with open(path, "rb") as handle:
            raw = handle.read()
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""),
                         "profiles/stable.json 里混了裸 LF：检出字节随平台变，记账的 sha 也跟着变")
        self.assertIn(b"\r\n", raw, "profiles/stable.json 的检出字节不是 CRLF")
        document = json.loads(raw.decode("utf-8"))
        self.assertEqual(document["schema"], "mmdm.physics.profile/2",
                         "被记账的字节不是新字段集的字节（schema 还停在旧版）")
        self.assertEqual(document["version"], "2.0.0")
        self.assertEqual(sorted(document.keys()),
                         sorted(["schema", "name", "version", "notes", "frame_rate", "substeps", "gravity",
                                 "solver", "erp", "erp2", "sleeping", "additional_damping", "joints", "preroll"]))
        # 重锚（预滚默认落地）：这里原来钉的是 preroll = 0 + 0 —— 格式升版那一票的前提是"这一步不动任何
        # 产物字节"，所以仓库那份带的是关闭值。现在它带的是交付默认值（混合 20 步 + 保持 200 步），
        # 而这条用例真正判的东西一个字都没变：**被记账的那份文件必须是纯 CRLF 的新字段集** ——
        # profile 一改值，manifest 的 physics.profile_sha256（= 这份检出字节的 sha256）就跟着换，
        # 行尾规则一丢，同一个内容在不同 core.autocrlf 下就有不同的 sha。
        self.assertEqual(document["preroll"], {"blend_steps": 20, "hold_steps": 200})
        # 反证：行尾一换，被记账的那个 sha 就换 —— 这条规则对它不是空转。
        self.assertNotEqual(hashlib.sha256(raw).hexdigest(),
                            hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(),
                            "行尾变了而 sha 没变：这条规则对这份文件没有分辨力")


if __name__ == "__main__":
    unittest.main(verbosity=2)
