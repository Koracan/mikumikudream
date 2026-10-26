#!/usr/bin/env python
#MISE description="票 07 的离线验收：无头 Blender 里导入我们的 .abc，与期望 JSON 逐帧比顶点"
"""不进整跑：Blender 是外部工具，CI 的缝只有 CLI。手跑：

    mise run blender_abc_check [tol]                                     -> abc_selftest 合成样例
    mise run blender_abc_check [tol] "<abc>" "<expected.json>" "<report.json>" [fps]
    mise run blender_abc_check cases                                    -> 票 07 全套验收

CASE 2/3/4/5 读库自己的 fixture（assets/fixtures/ 下进版本库的那些；没有任何一步先跑样机生成器，
分别缺哪一份就点名缺哪一份）：case 2 是 chain-hang（5 体链）与 single-body-drop 两对 pmx/vmd，
fps 取自 export_abc 自己写下的 manifest.timeline.fps；case 3 在静止姿势上按 PMX 顶点法线判每面
绕向；case 4 走同一条 fps 路；case 5 是 24fps 反控（1/30 秒的采样只落到 0..7 帧，帧范围与采样
对齐都破 —— 它不绿就说明 fps 那条路没被真的走到）。

退出码：0 绿 / 1 环境缺（blender / 脚本 / mmdm.exe / fixture 缺）/ 2 mmdm 导出或 selftest 失败 /
        3 比对没过（含「cases 里有的那条没过」）。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_TESTS = os.path.join(ROOT, "tests")
if _TESTS not in sys.path:
    sys.path.insert(0, _TESTS)

import tmp_root  # noqa: E402 —— 测试临时目录的唯一实现（tests/tmp_root.py），落点不再写第二份

SCRIPT = os.path.join(ROOT, "tests", "blender", "abc_check.py")
OUTDIR = tmp_root.tmp_dir("abc-blender")
FIXTURES = os.path.join(ROOT, "assets", "fixtures")
ENV_BLENDER = "MMDM_BLENDER_EXE"
TOL = "1e-5"   # 默认容差；命令行第一个参数可以改它

EXIT_OK = 0
EXIT_ENV = 1
EXIT_EXPORT = 2
EXIT_CHECK = 3

#: 库自带的 fixture（进版本库，永远在）—— 判产品要用的样本不许来自仓库外，也不许现场造。
REST_MODEL = os.path.join(FIXTURES, "content-rich.pmx")
ANIM_MODEL = os.path.join(FIXTURES, "chain-hang.pmx")
ANIM_MOTION = os.path.join(FIXTURES, "chain-hang.vmd")
#: case 2 的两对样机：pmx 与 vmd 都从已提交的字节取。
CASE2_STEMS = ("chain-hang", "single-body-drop")


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def blender():
    exe = os.environ.get(ENV_BLENDER, "")
    if not exe or not os.path.isfile(exe):
        fail("blender not found: %s (set %s)" % (exe or "<unset>", ENV_BLENDER))
        return None
    if not os.path.isfile(SCRIPT):
        fail("check script not found: %s" % SCRIPT)
        return None
    return exe


def mmdm():
    exe = os.path.join(ROOT, "build", "mmdm.exe")
    if not os.path.isfile(exe):
        fail("mmdm not found: %s (run mise run build first)" % exe)
        return None
    return exe


def export(cli, args):
    if subprocess.run([cli, *args]).returncode != 0:
        fail("mmdm export/selftest failed: %s" % " ".join(args[:2]))
        return False
    return True


def blender_check(exe, abc, expected, report, manifest="", fps=""):
    """--python-exit-code 3 让 Blender 侧脚本的失败变成进程退出码，而不是只打一行日志。"""
    args = [exe, "--background", "--python-exit-code", "3", "--python", SCRIPT, "--",
            "--abc", abc, "--expected", expected, "--report", report, "--tol", TOL]
    if manifest:
        args += ["--manifest", manifest]
    if fps:
        args += ["--fps", fps]
    print("[INFO] blender ... %s%s" % ("--manifest %s " % manifest if manifest else "",
                                      "--fps %s" % fps if fps else ""))
    return subprocess.run(args).returncode


def single(argv, exe):
    """默认用法：合成样例（或用调用方给好的 abc/expected/fps）比一次。"""
    global TOL
    if argv:
        TOL = argv[0]
    abc = argv[1] if len(argv) > 1 else os.path.join(OUTDIR, "selftest.abc")
    expected = argv[2] if len(argv) > 2 else os.path.join(OUTDIR, "expected.json")
    report = argv[3] if len(argv) > 3 else os.path.join(OUTDIR, "blender_report.json")
    fps = argv[4] if len(argv) > 4 else ""
    os.makedirs(OUTDIR, exist_ok=True)
    if not (os.path.isfile(abc) and os.path.isfile(expected)):
        cli = mmdm()
        if cli is None:
            return EXIT_ENV
        print('[INFO] "%s" abc_selftest --output "%s" --expected-file "%s"' % (cli, abc, expected))
        if not export(cli, ["abc_selftest", "--output", abc, "--expected-file", expected]):
            return EXIT_EXPORT
    else:
        print('[INFO] reusing "%s"' % abc)
    if blender_check(exe, abc, expected, report, "", fps) != 0:
        fail("blender abc check failed")
        return EXIT_CHECK
    print('[OK] blender abc round-trip: "%s"' % abc)
    return EXIT_OK


def cases(exe):
    """票 07 的五条验收。某一条没过只把整组标红（判词点名是哪一条）。"""
    cli = mmdm()
    if cli is None:
        return EXIT_ENV
    os.makedirs(OUTDIR, exist_ok=True)
    samples = [REST_MODEL, ANIM_MODEL, ANIM_MOTION]
    for stem in CASE2_STEMS:
        samples.append(os.path.join(FIXTURES, stem + ".pmx"))
        samples.append(os.path.join(FIXTURES, stem + ".vmd"))
    for path in samples:
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            fail("a library fixture is missing or empty in this checkout: %s（它们是 assets/fixtures/ 下进"
                 "版本库的文件，缺一份说明检出坏了；这一步不再跑样机生成器）" % path)
            return EXIT_ENV
    failures = []

    print("[CASE 1] abc_selftest synthetic mesh (t07a): frame range + loop order + outward winding")
    selftest = os.path.join(OUTDIR, "selftest.abc")
    if not export(cli, ["abc_selftest", "--output", selftest, "--expected-file",
                         os.path.join(OUTDIR, "selftest.json")]):
        return EXIT_EXPORT
    if blender_check(exe, selftest, os.path.join(OUTDIR, "selftest.json"),
                     os.path.join(OUTDIR, "report-selftest.json")) != 0:
        failures.append("case 1")

    print("[CASE 2] export_abc on the committed fixtures: chain-hang (5-body chain) + single-body-drop;")
    print("         fps comes from the manifest written by export_abc (timeline.fps)")
    for stem in CASE2_STEMS:
        abc = os.path.join(OUTDIR, stem + ".abc")
        expected = os.path.join(OUTDIR, stem + ".json")
        manifest = os.path.join(OUTDIR, stem + ".manifest.json")
        if not export(cli, ["export_abc", "--model", os.path.join(FIXTURES, stem + ".pmx"),
                            "--motion", os.path.join(FIXTURES, stem + ".vmd"), "--start", "0",
                            "--end", "10", "--profile", "stable", "--substeps", "2",
                            "--output", abc, "--expected-file", expected,
                            "--manifest", manifest]):
            return EXIT_EXPORT
        if blender_check(exe, abc, expected, os.path.join(OUTDIR, "report-%s.json" % stem),
                         manifest) != 0:
            failures.append("case 2 (%s)" % stem)

    print("[CASE 3] library fixture at REST pose (single sample) — carries the PMX per-vertex")
    print("         normals, so this is where the per-face winding check applies")
    rest = os.path.join(OUTDIR, "rest.abc")
    rest_manifest = os.path.join(OUTDIR, "rest.manifest.json")
    if not export(cli, ["export_abc", "--model", REST_MODEL, "--output", rest,
                        "--expected-file", os.path.join(OUTDIR, "rest.json"),
                        "--manifest", rest_manifest]):
        return EXIT_EXPORT
    if blender_check(exe, rest, os.path.join(OUTDIR, "rest.json"),
                     os.path.join(OUTDIR, "report-rest.json"), rest_manifest) != 0:
        failures.append("case 3")

    print("[CASE 4] library fixture + library motion, frames 0..9 with physics: scene fps comes")
    print("         from manifest.timeline.fps; the winding check is skipped (a rest-pose fact)")
    anim = os.path.join(OUTDIR, "anim.abc")
    anim_json = os.path.join(OUTDIR, "anim.json")
    anim_manifest = os.path.join(OUTDIR, "anim.manifest.json")
    if not export(cli, ["export_abc", "--model", ANIM_MODEL, "--motion", ANIM_MOTION,
                        "--start", "0", "--end", "9", "--profile", "stable", "--substeps", "2",
                        "--output", anim, "--expected-file", anim_json,
                        "--manifest", anim_manifest]):
        return EXIT_EXPORT
    if blender_check(exe, anim, anim_json, os.path.join(OUTDIR, "report-anim.json"),
                     anim_manifest) != 0:
        failures.append("case 4")

    print("[CASE 5] NEGATIVE CONTROL for the fps: the same animated ABC in a 24fps scene must FAIL")
    if blender_check(exe, anim, anim_json, os.path.join(OUTDIR, "report-anim-24fps.json"),
                     anim_manifest, "24") == 0:
        fail("the 24fps control unexpectedly PASSED — the fps path is not being exercised")
        failures.append("case 5")
    else:
        print("[OK] the 24fps control failed as expected (ABC carries no fps; the manifest is the")
        print("     only source)")

    if failures:
        fail("ticket 07 acceptance: some cases failed: %s" % ", ".join(failures))
        return EXIT_CHECK
    print("[OK] ticket 07 acceptance: all cases passed")
    return EXIT_OK


def main(argv):
    exe = blender()
    if exe is None:
        return EXIT_ENV
    if argv and argv[0].lower() == "cases":
        return cases(exe)
    return single(argv, exe)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

