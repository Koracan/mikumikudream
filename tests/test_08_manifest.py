#!/usr/bin/env python3
"""票 08（t08a：manifest 写出/校验 + report 算子 + 确定性比较器）的 CLI 缝测试。

只经 subprocess 跑 mmdm 与 tools/ 脚本（plan §7 的唯一测试缝）：

  * manifest 写出后能读回，字段与 plan §6.1 逐条对得上（含 timeline.fps、conventions.unit、
    physics.profile_sha256），且哈希/字节数与 Python hashlib 独立算出来的一致；
  * 改一个 output 的字节 -> report --verify **必须失败**、rc 非 0，错误文本指出文件与期望/实际哈希；
  * 缺文件 / 字段缺失 / schema 版本不匹配 -> 失败且信息明确；
  * 同一 manifest 连写两次逐位相同；打开 --stamp 时除 generated_at_utc 外逐位相同；
  * tools/check_determinism.py：用一个真实的（含 manifest 的）命令证明它**会绿**，
    再用两个反例证明它**会红**（时间戳输出；以及把 --stamp 字段的豁免关掉）；
  * abc_selftest 当"一个真实产物"串起来：产出 ABC -> 写 manifest -> verify 通过 -> 改一字节 -> verify 失败。

所有产物写在 build/test-tmp/t08 下（绝对路径；不依赖 %TEMP%，运行期环境是空的）。
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MMDM = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
PYTHON = sys.executable
CHECK_DETERMINISM = os.path.join(ROOT, "tools", "check_determinism.py")
FIXTURE_PMX = os.path.join(ROOT, "assets", "fixtures", "single-body-drop.pmx")
TMP = os.path.join(ROOT, "build", "test-tmp", "t08")

SCHEMA = "mmdm.manifest/1"


def run_mmdm(*argv, timeout=300, cwd=None):
    return subprocess.run([MMDM, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=cwd or ROOT)


def run_tool(argv, timeout=900):
    return subprocess.run([PYTHON, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=ROOT)


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


def read_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path, payload):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)
    return path


def corrupt_one_byte(path, offset=16):
    with open(path, "r+b") as handle:
        handle.seek(offset)
        original = handle.read(1)
        handle.seek(offset)
        handle.write(bytes([original[0] ^ 0xFF]) if original else b"X")


class ManifestTestCase(unittest.TestCase):
    """公共脚手架：一份 profile、一个真实产物（abc_selftest 写的 ABC）、一份写好的 manifest。"""

    @classmethod
    def setUpClass(cls):
        if not os.path.isfile(MMDM):
            raise AssertionError("找不到 mmdm: %s（先跑 tools\\build.bat）" % MMDM)
        os.makedirs(TMP, exist_ok=True)
        cls.profile = os.path.join(TMP, "stable.json")   # 文件名即 profile 名（report 用 file stem 兜底）
        with open(cls.profile, "w", encoding="utf-8") as handle:
            handle.write('{"name": "stable", "version": 1, "note": "t08 test profile"}\n')

    def setUp(self):
        self.case_dir = os.path.join(TMP, self._testMethodName)
        shutil.rmtree(self.case_dir, ignore_errors=True)
        os.makedirs(self.case_dir)
        self.abc = os.path.join(self.case_dir, "mesh.abc")
        self.expected = os.path.join(self.case_dir, "expected.json")
        self.manifest = os.path.join(self.case_dir, "manifest.json")

    def make_abc(self):
        process = run_mmdm("abc_selftest", "--output", self.abc, "--expected-file", self.expected)
        self.assertEqual(process.returncode, 0, "abc_selftest 失败: %r %r" % (process.stdout, process.stderr))

    def write_manifest(self, *extra, outputs=None, inputs=None):
        argv = ["report", "--write-manifest", self.manifest]
        argv += ["--inputs", inputs] if inputs else ["--inputs", "model=" + FIXTURE_PMX]
        argv += ["--outputs", outputs if outputs else "mesh_abc=" + self.abc]
        argv += ["--profile", self.profile, "--substeps", "2", "--fps", "30", "--start", "0", "--end", "4"]
        argv += ["--operators", "export_abc"]
        argv += list(extra)
        process = run_mmdm(*argv)
        self.assertEqual(process.returncode, 0, "report --write-manifest 失败: %r %r" % (process.stdout, process.stderr))
        return process


class ManifestSchemaTest(ManifestTestCase):
    """plan §6.1 的字段必须逐条写全，且哈希/字节数要与独立的 Python 计算一致。"""

    def test_written_manifest_round_trips_with_plan_6_1_fields(self):
        self.make_abc()
        self.write_manifest()
        self.assertTrue(os.path.isfile(self.manifest))

        parsed = read_json(self.manifest)
        self.assertEqual(parsed["schema"], SCHEMA)
        # 工具自称 = 顶层 CMakeLists.txt 的 project() 名（与二进制横幅一致）
        self.assertEqual(parsed["tool"]["name"], "MikuMikuDream")
        self.assertEqual(parsed["tool"]["version"], "0.1.0")
        self.assertEqual(parsed["tool"]["build_kind"], "Release")
        self.assertEqual(parsed["bullet"]["version"], "2.76")
        self.assertEqual(parsed["bullet"]["bt_bullet_version"], 276)
        self.assertEqual(parsed["conventions"]["coordinate_system"], "mmd")
        self.assertEqual(parsed["conventions"]["handedness"], "left")
        self.assertEqual(parsed["conventions"]["up_axis"], "y")
        self.assertEqual(parsed["conventions"]["unit"], "mmd_unit_8cm")
        self.assertEqual(parsed["conventions"]["fps"], 30)
        self.assertEqual(parsed["timeline"], {"fps": 30, "start": 0, "end": 4, "frames": 5})
        self.assertEqual(parsed["physics"]["profile_name"], "stable")
        self.assertEqual(parsed["physics"]["profile_version"], 1)
        self.assertEqual(parsed["physics"]["profile_sha256"], sha256_of(self.profile))
        self.assertEqual(parsed["physics"]["substeps"], 2)
        self.assertEqual(parsed["physics"]["gravity"], [0, -98, 0])
        self.assertEqual([operator["name"] for operator in parsed["operators"]], ["export_abc"])

        self.assertEqual(len(parsed["inputs"]), 1)
        entry = parsed["inputs"][0]
        self.assertEqual(entry["role"], "model")
        self.assertEqual(entry["sha256"], sha256_of(FIXTURE_PMX))
        self.assertEqual(entry["bytes"], os.path.getsize(FIXTURE_PMX))
        self.assertNotIn("\\", entry["path"], "路径必须用正斜杠（plan §6.1 硬要求 6）")

        self.assertEqual(len(parsed["outputs"]), 1)
        output = parsed["outputs"][0]
        self.assertEqual(output["role"], "mesh_abc")
        self.assertEqual(output["sha256"], sha256_of(self.abc))
        self.assertEqual(output["bytes"], os.path.getsize(self.abc))
        # 生成物里绝不能混进墙钟时间（除非显式 --stamp）
        self.assertNotIn("generated_at_utc", parsed)

    def test_summary_json_is_one_document_on_stdout(self):
        self.make_abc()
        self.write_manifest()
        process = run_mmdm("report", "--manifest", self.manifest, "--format", "json")
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        # stdout 必须整体就是一个 JSON 文档（与票 03 的 inspect 同一约定）
        self.assertTrue(process.stdout.lstrip().startswith("{"), process.stdout[:200])
        summary = json.loads(process.stdout)
        self.assertEqual(summary["schema"], "mmdm.report/1")
        self.assertEqual(summary["mode"], "manifest")
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["manifest"]["timeline"]["fps"], 30)
        self.assertEqual(summary["manifest"]["conventions"]["unit"], "mmd_unit_8cm")
        self.assertEqual(summary["manifest"]["physics"]["profile_sha256"], sha256_of(self.profile))
        self.assertEqual(summary["warning_count"], 0, "刚写出的 manifest 不该有缺失/大小不符的条目")

    def test_summary_text_reports_the_key_numbers(self):
        self.make_abc()
        self.write_manifest()
        process = run_mmdm("report", "--manifest", self.manifest)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        out = process.stdout
        self.assertIn("[OK]", out)
        self.assertIn("Bullet 2.76 (BT_BULLET_VERSION=276)", out)
        self.assertIn("physics profile=stable version=1", out)
        self.assertIn("sha256=" + sha256_of(self.profile), out)
        self.assertIn("tool MikuMikuDream 0.1.0 (Release)", out)   # 与顶层 CMakeLists 的 project() 同源
        self.assertIn("substeps=2", out)
        self.assertIn("timeline fps=30 start=0 end=4 frames=5", out)
        self.assertIn("warnings (0)", out)

    def test_sha256_matches_python_across_padding_and_chunk_boundaries(self):
        # 自己实现的流式 SHA-256（1 MiB 一块）必须与 Python hashlib 逐位一致：
        # 尺寸特意覆盖填充边界（55/56/64）与**流式块边界**（1048576 / 1048577）。
        sizes = [0, 1, 55, 56, 63, 64, 65, 1000, 1048576, 1048577, 1200000]
        entries = []
        expected = {}
        for size in sizes:
            path = os.path.join(self.case_dir, "probe-%d.bin" % size)
            payload = (bytes(range(256)) * ((size // 256) + 1))[:size]
            write_bytes(path, payload)
            expected[path.replace(os.sep, "/")] = hashlib.sha256(payload).hexdigest()   # manifest records forward slashes
            entries.append("probe%d=%s" % (size, path))

        process = run_mmdm("report", "--write-manifest", self.manifest,
                           "--outputs", ",".join(entries),
                           "--profile", self.profile, "--start", "0", "--end", "0")
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        parsed = read_json(self.manifest)
        self.assertEqual(len(parsed["outputs"]), len(sizes))
        for entry in parsed["outputs"]:
            self.assertEqual(entry["sha256"], expected[entry["path"]], "sha256 与 hashlib 不一致: %s" % entry["path"])
            self.assertEqual(entry["bytes"], os.path.getsize(entry["path"]))

        verify = run_mmdm("report", "--verify", self.manifest)
        self.assertEqual(verify.returncode, 0, "verify 失败: %r %r" % (verify.stdout, verify.stderr))


class ManifestVerifyFailureTest(ManifestTestCase):
    """校验器必须**会失败**，而且要指出是哪个文件、期望什么、实际什么。"""

    def test_verify_passes_for_a_fresh_manifest(self):
        self.make_abc()
        self.write_manifest()
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        self.assertIn("[OK]", process.stdout)

    def test_changed_output_byte_fails_and_names_file_expected_and_actual(self):
        self.make_abc()
        self.write_manifest()
        recorded = read_json(self.manifest)["outputs"][0]["sha256"]

        corrupt_one_byte(self.abc, offset=32)
        actual = sha256_of(self.abc)
        self.assertNotEqual(actual, recorded, "测试本身无效：改字节后哈希没变")

        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0, "改了 output 的字节，report --verify 必须失败")
        out = process.stdout + process.stderr
        self.assertIn("[FAIL]", out)
        self.assertIn(self.abc.replace(os.sep, "/"), out, "错误文本必须指出是哪个文件")
        self.assertIn(recorded, out, "错误文本必须给出期望哈希")
        self.assertIn(actual, out, "错误文本必须给出实际哈希")

    def test_changed_size_fails_even_without_looking_at_the_hash(self):
        self.make_abc()
        self.write_manifest()
        # 追加一个字节：字节数不符，sha256 也必然不符，两条信息都要报出来
        with open(self.abc, "ab") as handle:
            handle.write(b"!")
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        out = process.stdout + process.stderr
        self.assertIn("bytes mismatch", out)
        self.assertIn(str(os.path.getsize(self.abc)), out)

    def test_missing_output_file_fails_with_a_clear_message(self):
        self.make_abc()
        self.write_manifest()
        os.remove(self.abc)
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        out = process.stdout + process.stderr
        self.assertIn("file not found", out)
        self.assertIn("mesh.abc", out)
        self.assertIn("outputs[0]", out)

    def test_missing_file_of_a_python_written_manifest_also_fails(self):
        # 手写的 manifest（不经过我们的写入器）：校验器不能只在"自己写出来的文件"上有效
        manifest = {
            "schema": SCHEMA,
            "tool": {"name": "MikuMikuDream", "version": "0.1.0", "build_kind": "Release"},
            "bullet": {"version": "2.76", "bt_bullet_version": 276},
            "conventions": {"coordinate_system": "mmd", "handedness": "left", "up_axis": "y",
                            "unit": "mmd_unit_8cm", "fps": 30},
            "timeline": {"fps": 30, "start": 0, "end": 0, "frames": 1},
            "physics": {"profile_name": "stable", "profile_version": 1,
                        "profile_sha256": sha256_of(self.profile), "substeps": 1, "gravity": [0, -98, 0]},
            "inputs": [],
            "outputs": [{"role": "baked_motion", "path": "nope/does-not-exist.vmd",
                         "sha256": hashlib.sha256(b"anything").hexdigest(), "bytes": 8}],
            "operators": [{"name": "bake", "params": {"model": "witness-model.pmx", "profile": "stable"}}],
        }
        write_json(self.manifest, manifest)
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("file not found", process.stdout + process.stderr)

        # 摘要模式不该因为文件不在就失败，但要把警告数与警告内容说出来
        summary = run_mmdm("report", "--manifest", self.manifest)
        self.assertEqual(summary.returncode, 0, "stderr=%r" % summary.stderr)
        self.assertIn("warnings (1)", summary.stdout)
        self.assertIn("[WARN]", summary.stdout)

    def test_missing_required_field_fails_with_the_field_name(self):
        self.make_abc()
        self.write_manifest()
        parsed = read_json(self.manifest)
        del parsed["timeline"]["fps"]
        write_json(self.manifest, parsed)
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("timeline.fps", process.stdout + process.stderr)

    def test_missing_profile_section_fails(self):
        self.make_abc()
        self.write_manifest()
        parsed = read_json(self.manifest)
        del parsed["physics"]
        write_json(self.manifest, parsed)
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("physics", process.stdout + process.stderr)

    def test_wrong_type_fails_with_the_field_name(self):
        self.make_abc()
        self.write_manifest()
        parsed = read_json(self.manifest)
        parsed["timeline"]["frames"] = "five"
        write_json(self.manifest, parsed)
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("timeline.frames", process.stdout + process.stderr)

    def test_bad_schema_version_fails_with_a_clear_message(self):
        self.make_abc()
        self.write_manifest()
        parsed = read_json(self.manifest)
        parsed["schema"] = "mmdm.manifest/2"
        write_json(self.manifest, parsed)
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        out = process.stdout + process.stderr
        self.assertIn("unsupported schema", out)
        self.assertIn("mmdm.manifest/2", out)
        self.assertIn(SCHEMA, out)

    def test_not_json_and_not_a_file_fail_clearly(self):
        with open(self.manifest, "w", encoding="utf-8") as handle:
            handle.write("this is not json")
        process = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("not valid JSON", process.stdout + process.stderr)

        process = run_mmdm("report", "--verify", os.path.join(self.case_dir, "missing-manifest.json"))
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("cannot open manifest", process.stdout + process.stderr)

    def test_json_format_failure_still_prints_one_json_document(self):
        self.make_abc()
        self.write_manifest()
        corrupt_one_byte(self.abc, offset=32)
        process = run_mmdm("report", "--verify", self.manifest, "--format", "json")
        self.assertNotEqual(process.returncode, 0)
        self.assertTrue(process.stdout.lstrip().startswith("{"), process.stdout[:200])
        parsed = json.loads(process.stdout)   # stdout 必须仍然只有一份 JSON
        self.assertFalse(parsed["ok"])
        self.assertEqual(parsed["entries_failed"], 1)
        self.assertEqual(parsed["problems"][0]["entry"], "outputs[0]")
        self.assertIn("mesh.abc", parsed["problems"][0]["path"])

    def test_report_needs_exactly_one_mode(self):
        process = run_mmdm("report")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("exactly one of", process.stdout + process.stderr)
        process = run_mmdm("report", "--manifest", self.manifest, "--verify", self.manifest)
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("exactly one of", process.stdout + process.stderr)


class ManifestDeterminismTest(ManifestTestCase):
    """plan §6.1 硬要求 1：同一输入连跑两次 -> manifest 逐位相同；--stamp 只多一行时间戳。"""

    def test_two_writes_are_bit_identical(self):
        self.make_abc()
        first = os.path.join(self.case_dir, "manifest-a.json")
        second = os.path.join(self.case_dir, "manifest-b.json")
        for target in (first, second):
            process = run_mmdm("report", "--write-manifest", target,
                               "--inputs", "model=" + FIXTURE_PMX, "--outputs", "mesh_abc=" + self.abc,
                               "--profile", self.profile, "--end", "4")
            self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        with open(first, "rb") as handle:
            bytes_a = handle.read()
        with open(second, "rb") as handle:
            bytes_b = handle.read()
        self.assertEqual(bytes_a, bytes_b, "两次写出的 manifest 不是逐位相同")
        self.assertEqual(sha256_of(first), sha256_of(second))
        self.assertNotIn(b"generated_at_utc", bytes_a)

    def test_stamp_only_differs_in_the_stamp_field(self):
        self.make_abc()
        plain = os.path.join(self.case_dir, "plain.json")
        stamped = os.path.join(self.case_dir, "stamped.json")
        common = ["--inputs", "model=" + FIXTURE_PMX, "--outputs", "mesh_abc=" + self.abc,
                  "--profile", self.profile, "--end", "4"]
        self.assertEqual(run_mmdm("report", "--write-manifest", plain, *common).returncode, 0)
        self.assertEqual(run_mmdm("report", "--write-manifest", stamped, "--stamp", "1", *common).returncode, 0)

        parsed = read_json(stamped)
        self.assertRegex(parsed["generated_at_utc"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

        # 去掉那一行（字段是最后一个成员）之后必须逐位相同
        with open(plain, "r", encoding="utf-8") as handle:
            plain_text = handle.read()
        with open(stamped, "r", encoding="utf-8") as handle:
            stamped_text = handle.read()
        stripped = re.sub(r',"generated_at_utc":"[^"]*"', "", stamped_text)
        self.assertEqual(plain_text, stripped, "除 generated_at_utc 外必须逐位相同")

    def test_two_runs_with_stamp_differ_only_in_the_stamp_field(self):
        self.make_abc()
        first = os.path.join(self.case_dir, "stamp-a.json")
        second = os.path.join(self.case_dir, "stamp-b.json")
        common = ["--stamp", "1", "--inputs", "model=" + FIXTURE_PMX, "--outputs", "mesh_abc=" + self.abc,
                  "--profile", self.profile, "--end", "4"]
        self.assertEqual(run_mmdm("report", "--write-manifest", first, *common).returncode, 0)
        self.assertEqual(run_mmdm("report", "--write-manifest", second, *common).returncode, 0)
        with open(first, "r", encoding="utf-8") as handle:
            text_a = re.sub(r',"generated_at_utc":"[^"]*"', "", handle.read())
        with open(second, "r", encoding="utf-8") as handle:
            text_b = re.sub(r',"generated_at_utc":"[^"]*"', "", handle.read())
        self.assertEqual(text_a, text_b)

    def test_write_mode_rejects_inconsistent_timeline(self):
        process = run_mmdm("report", "--write-manifest", os.path.join(self.case_dir, "bad.json"),
                           "--profile", self.profile, "--start", "3", "--end", "1")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("--end", process.stdout + process.stderr)

    def test_write_mode_requires_a_profile(self):
        process = run_mmdm("report", "--write-manifest", os.path.join(self.case_dir, "bad.json"),
                           "--end", "4")
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("--profile", process.stdout + process.stderr)


class RelativePathResolutionTest(ManifestTestCase):
    """entry 的相对路径要按「manifest 所在目录优先」解析：manifest 是跟着产物一起走的文档。"""

    def test_verify_prefers_the_file_next_to_the_manifest(self):
        # 判别用例：真产物与 manifest 在 sub/ 里，父目录（= --verify 的 cwd）放一个**同名但内容不同**的诱饵。
        # 只有"manifest 所在目录优先"才会 rc 0；cwd 优先会去核诱饵并失败 —— 两种顺序在这条上结论相反。
        sub = os.path.join(self.case_dir, "sub")
        os.makedirs(sub)
        real_abc = os.path.join(sub, "mesh.abc")
        process = run_mmdm("abc_selftest", "--output", "mesh.abc", "--expected-file", "expected.json", cwd=sub)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        manifest = os.path.join(sub, "manifest.json")
        process = run_mmdm("report", "--write-manifest", "manifest.json",
                           "--inputs", "model=" + FIXTURE_PMX, "--outputs", "mesh_abc=mesh.abc",
                           "--profile", self.profile, "--operators", "export_abc", "--end", "4", cwd=sub)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)

        parsed = read_json(manifest)
        self.assertEqual(parsed["outputs"][0]["path"], "mesh.abc", "记录的是相对路径，才谈得上搬走")
        self.assertEqual(parsed["outputs"][0]["sha256"], sha256_of(real_abc))

        decoy = write_bytes(os.path.join(self.case_dir, "mesh.abc"), b"decoy" * 64)
        self.assertNotEqual(parsed["outputs"][0]["sha256"], sha256_of(decoy), "诱饵必须与真产物不同")
        self.assertNotEqual(parsed["outputs"][0]["bytes"], os.path.getsize(decoy))

        # 在**父目录**里跑 --verify：必须核 manifest 旁边那一份（rc 0），而不是 cwd 里的同名诱饵
        verify = run_mmdm("report", "--verify", manifest, cwd=self.case_dir)
        self.assertEqual(verify.returncode, 0,
                         "cwd 里有同名诱饵时必须仍然核 manifest 旁边那一份: %r %r" % (verify.stdout, verify.stderr))
        self.assertIn("[OK]", verify.stdout)

        # 摘要模式的警告数也要按同一规则（诱饵大小不同，若挑了诱饵就会报 warning）
        summary = run_mmdm("report", "--manifest", manifest, cwd=self.case_dir)
        self.assertEqual(summary.returncode, 0, "stderr=%r" % summary.stderr)
        self.assertIn("warnings (0)", summary.stdout)

    def test_cwd_is_still_used_as_a_fallback(self):
        # 兜底：manifest 旁边没有那个文件时，仍允许按 cwd 口径找（不把老用法一刀切死）
        sub = os.path.join(self.case_dir, "sub")
        os.makedirs(sub)
        stray = write_bytes(os.path.join(self.case_dir, "stray.bin"), b"stray-bytes")
        manifest = os.path.join(sub, "manifest.json")
        process = run_mmdm("report", "--write-manifest", manifest, "--outputs", "probe=stray.bin",
                           "--profile", self.profile, "--end", "0", cwd=self.case_dir)
        self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
        parsed = read_json(manifest)
        self.assertEqual(parsed["outputs"][0]["sha256"], sha256_of(stray))
        verify = run_mmdm("report", "--verify", manifest, cwd=self.case_dir)
        self.assertEqual(verify.returncode, 0, "manifest 旁边没有该文件时应回落到 cwd: %r %r" % (verify.stdout, verify.stderr))


DETERMINISM_DRIVER = '''
"""tools/check_determinism.py 的被测命令：在两个 run 目录里各跑一遍真实管线（含 manifest）。"""
import os
import re
import shutil
import subprocess
import sys

out = os.path.abspath(sys.argv[1])
mmdm = sys.argv[2]
fixture = sys.argv[3]
run = sys.argv[4]     # check_determinism.py substitutes {run} with 1 / 2

# 输入复制进本次运行的目录，并在 manifest 里用**相对路径**记录：
# 这样两次运行的 manifest 文本才可能逐位相同（绝对路径里含各自的 run 目录名）。
shutil.copyfile(fixture, os.path.join(out, "input.pmx"))
with open(os.path.join(out, "profile.json"), "w", encoding="utf-8") as handle:
    handle.write('{"name": "stable", "version": 1}\\n')


def run(*argv):
    process = subprocess.run([mmdm, *argv], cwd=out, capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
    if process.returncode != 0:
        sys.stderr.write(process.stdout + process.stderr)
        raise SystemExit("mmdm %s failed with rc=%d" % (argv[0], process.returncode))


run("abc_selftest", "--output", "mesh.abc", "--expected-file", "expected.json")
run("report", "--write-manifest", "manifest.json",
    "--inputs", "model=input.pmx",
    "--outputs", "mesh_abc=mesh.abc",
    "--profile", "profile.json",
    "--substeps", "2", "--fps", "30", "--start", "0", "--end", "4",
    "--operators", "export_abc", "--stamp", "1")

# mmdm 的 generated_at_utc 只到秒：两次运行有概率落在同一秒，那样"两次逐位相同"就退化成没有差异。
# 为了让"豁免字段确实被豁免"每次都成立，把它改写成一份只随 run 变化的固定时间戳：
# 两个 run 的差别被严格限制在豁免字段内（这正是 plan §6.1 硬要求 1 允许的差别）。
manifest_path = os.path.join(out, "manifest.json")
with open(manifest_path, "r", encoding="utf-8", newline="") as handle:
    text = handle.read()
text, count = re.subn(r'"generated_at_utc":"[^"]*"', '"generated_at_utc":"2001-01-01T00:00:0%sZ"' % run, text)
if count != 1:
    raise SystemExit("driver expected exactly one generated_at_utc, found %d" % count)
with open(manifest_path, "w", encoding="utf-8", newline="") as handle:
    handle.write(text)
'''


class DeterminismCheckerTest(ManifestTestCase):
    """tools/check_determinism.py：既要在真实命令上绿，也要在反例上红。"""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.driver = os.path.join(TMP, "determinism_driver.py")
        with open(cls.driver, "w", encoding="utf-8") as handle:
            handle.write(DETERMINISM_DRIVER)

    def checker(self, *extra, command):
        workdir = os.path.join(self.case_dir, "work")
        return run_tool([CHECK_DETERMINISM, "--workdir", workdir, *extra, "--", *command])

    def test_real_pipeline_is_deterministic(self):
        process = self.checker(command=[PYTHON, self.driver, "{out}", MMDM, FIXTURE_PMX, "{run}"])
        out = process.stdout + process.stderr
        self.assertEqual(process.returncode, 0, out)
        self.assertIn("[OK] deterministic", out)
        # manifest 带 --stamp：豁免字段必须被识别出来，否则这条会假红
        self.assertIn("manifest.json", out)
        self.assertIn("differs only in ignored JSON field(s) generated_at_utc", out)

    def test_checker_fails_when_the_stamp_exemption_is_disabled(self):
        # 反例 1：同一份 manifest 连写两次，字节确实只差 generated_at_utc；
        # 关掉豁免后比较器**必须**报失败（证明豁免是可关闭的、比较本身是逐字节的）。
        process = self.checker("--no-ignore-json-fields",
                               command=[PYTHON, self.driver, "{out}", MMDM, FIXTURE_PMX, "{run}"])
        out = process.stdout + process.stderr
        self.assertNotEqual(process.returncode, 0, "关掉豁免后应当报失败:\n" + out)
        self.assertIn("manifest.json", out)
        self.assertIn("sha256", out)

    def test_checker_fails_on_a_deliberately_nondeterministic_command(self):
        # 反例 2：故意输出带纳秒时间戳的文件 -> 比较器必须报失败并点名该文件。
        # 一个不会失败的检查不是证据（本仓库的规矩）。
        process = self.checker(command=[PYTHON, "-c",
                                        "import sys,time;open(sys.argv[1],'w').write(str(time.time_ns()))",
                                        "{out}/stamp.txt"])
        out = process.stdout + process.stderr
        self.assertNotEqual(process.returncode, 0, "不确定的命令必须被判失败:\n" + out)
        self.assertIn("stamp.txt", out)
        self.assertIn("[FAIL]", out)

    def test_checker_fails_when_a_file_only_exists_in_one_run(self):
        process = self.checker(command=[PYTHON, "-c",
                                        "import os,sys;open(os.path.join(sys.argv[1], sys.argv[2]), 'w').write('x')",
                                        "{out}", "{run}.txt"])
        out = process.stdout + process.stderr
        self.assertNotEqual(process.returncode, 0, out)
        self.assertIn("run1 only", out)


class AbcSelftestEndToEndTest(ManifestTestCase):
    """票面验收：一个真实产物（票 07 的 abc_selftest）串起 写出 -> verify 通过 -> 改一字节 -> verify 失败。"""

    def test_abc_artifact_round_trip(self):
        self.make_abc()
        self.assertGreater(os.path.getsize(self.abc), 1024)
        self.write_manifest(outputs="mesh_abc=" + self.abc, inputs="model=" + FIXTURE_PMX)

        parsed = read_json(self.manifest)
        self.assertEqual(parsed["outputs"][0]["sha256"], sha256_of(self.abc))

        ok = run_mmdm("report", "--verify", self.manifest)
        self.assertEqual(ok.returncode, 0, "stderr=%r" % ok.stderr)
        self.assertIn("[OK]", ok.stdout)

        corrupt_one_byte(self.abc, offset=64)
        bad = run_mmdm("report", "--verify", self.manifest)
        self.assertNotEqual(bad.returncode, 0, "改过一字节的 ABC 必须让 --verify 失败")
        self.assertIn(parsed["outputs"][0]["sha256"], bad.stdout + bad.stderr)
        self.assertIn(sha256_of(self.abc), bad.stdout + bad.stderr)

    def test_two_bakes_write_the_same_manifest_and_artifact(self):
        # 「同一输入 + 同一二进制连跑两次，产物与 manifest 逐位相同」（票面验收第 3 条）。
        # 两次运行各自在**独立目录**里产出，manifest 里的产物路径用相对路径记录
        # （相对路径是 manifest 目录口径，见 report/manifest.h），这样两份 manifest 才可能逐位相同。
        manifests = []
        for name in ("run1", "run2"):
            run_dir = os.path.join(self.case_dir, name)
            os.makedirs(run_dir)
            process = run_mmdm("abc_selftest", "--output", "mesh.abc", "--expected-file", "expected.json",
                               cwd=run_dir)
            self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
            process = run_mmdm("report", "--write-manifest", "manifest.json",
                               "--inputs", "model=" + FIXTURE_PMX,
                               "--outputs", "mesh_abc=mesh.abc",
                               "--profile", self.profile, "--operators", "export_abc", "--end", "4",
                               cwd=run_dir)
            self.assertEqual(process.returncode, 0, "stderr=%r" % process.stderr)
            manifests.append(os.path.join(run_dir, "manifest.json"))

        first_abc = os.path.join(self.case_dir, "run1", "mesh.abc")
        second_abc = os.path.join(self.case_dir, "run2", "mesh.abc")
        self.assertEqual(sha256_of(first_abc), sha256_of(second_abc), "abc_selftest 两次产物必须逐位相同")
        self.assertEqual(sha256_of(manifests[0]), sha256_of(manifests[1]), "两份 manifest 必须逐位相同")
        # 逐位相同之外还要能用：从任意 cwd 校验都要过（相对路径按 manifest 目录兜底解析）
        verify = run_mmdm("report", "--verify", manifests[1])
        self.assertEqual(verify.returncode, 0, "stderr=%r" % verify.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
