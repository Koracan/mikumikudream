#!/usr/bin/env python3
"""测试入口：按 glob 收集 tests/test_*.py 并用 unittest 跑。

唯一的测试缝是 CLI（plan §7）：测试只通过 subprocess 跑 mmdm，断言退出码与 stdout/stderr。

**陈旧二进制守卫（D3）**：直接跑本脚本时，若被测的 `build/mmdm.exe` 比它的**构建输入**还旧，
默认**拒绝运行**（rc=2）并提示跑 `tools\\test.bat`。理由：`tools\\test.bat` 先 build 再跑，
构建失败时连一行 `Ran N tests` 都不会有；而**直接跑本脚本**是"拿旧 exe 跑出假绿"的唯一入口。

三类文件三种判法（细节见下面 NON_BUILD_SUFFIXES 那段注释）：
  * 源码/头（`src/**/*.cpp`、`*.h`）-> 跟 exe 比 mtime；
  * 构建描述（`src/**/CMakeLists.txt`、`*.cmake`）-> 跟构建系统自己的产物 `build/build.ninja` 比 mtime
    （改描述但没 configure 会被抓到；改了描述又正常 build 过则不会永久卡住入口）；
  * 文档（`src/**/*.md`）-> 完全不参与判定（文档不进二进制；否则改一句 README 就会永久卡住入口：
    ninja 认为 "no work to do"、exe 的 mtime 不会变）。
运行时输入（`profiles/*.json` 等，不在 `src/` 下）与本守卫无关。
特殊情况可用 `--allow-stale-binary` 显式放行（会打 WARN）。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器，或直接 cmd /c tools\\test.bat）：
  <python> tests/run_all.py [--mmdm <mmdm.exe>] [--pattern test_*.py] [--list] [--allow-stale-binary]
退出码：0 = 全绿；1 = 有测试失败；2 = 环境/参数错误（含"拒绝在陈旧二进制上跑"）。
"""
import argparse
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# ---- "哪些文件算构建输入"是从构建系统本身推导的，不是拍脑袋 ----
#
# 实测 census（本仓库 src/** 全部文件）：41 个 *.cpp / 31 个 *.h / 11 个 CMakeLists.txt / 1 个 *.md。
# 三类的判法各不相同：
#
#   * 源码与头（*.cpp / *.h）：被各层 CMakeLists 的
#     `file(GLOB ... CONFIGURE_DEPENDS "*.cpp")`（或 cli 的 add_executable 显式列表）收进编译；
#     头文件经 MSVC 的 depfile 参与编译。改它们一定会重编重链 -> **与 exe 比 mtime**（主判据）。
#   * 构建描述（CMakeLists.txt / *.cmake）：由 cmake 消费。它"已经被消费"这件事由构建系统**自己的产物**
#     `build/build.ninja` 记录 -> **与 build/build.ninja 比 mtime**，不跟 exe 比。
#     理由：改一句注释这种没有实质变化的编辑，cmake 重跑后 ninja 无事可做、exe 的 mtime 不会前进，
#     拿它跟 exe 比就会**永久**卡死测试入口（E7 在 *.md 上踩过的同一个坑，这里提前堵掉）。
#     反方向也不漏：描述比 build.ninja 新 = "改了描述但还没 configure" -> 判陈旧。
#   * 文档（*.md）：任何构建规则都不读 -> 完全不参与判定（E7）。
#
# 逐个给结论（父 agent 要求把"哪些算构建输入"讨论到底，别从一个坑换到另一个坑）：
#   * `*.cpp` / `*.h`        -> **是**构建输入（GLOB 收源文件；头经 depfile 参与编译）-> 跟 exe 比。
#   * `CMakeLists.txt`        -> **是**构建描述（cmake 读它）-> 跟 `build/build.ninja` 比。
#     实测：往里加一行注释再 build，cmake 会重跑但 ninja 无事可做、exe 的 mtime **不动**（差 0 秒）——
#     拿它跟 exe 比就会把测试入口**永久**卡死；所以必须跟 build.ninja（配置印记）比。
#   * `*.cmake`               -> 同 `CMakeLists.txt`（构建描述；src/ 下目前没有，规则先备好）。
#   * `profiles/*.json` 等运行时输入 -> **不是**构建输入，而且**不在 src/ 下** -> 本守卫根本不看它们。
#     实测：`profiles/stable.json` 在仓库根，src/ 下一个 `.json` 都没有；改 profile 不需要重建 exe，
#     所以"看不看它"对 exe 的新旧毫无意义（看了才是错的）。
#   * `tools/*.bat`（`build.bat` 等） -> **不是** exe 的输入，也不在 src/ 下 -> 守卫不看。
#     它们变了就是"构建流程变了"，跑一遍 tools\test.bat 即可；不存在"exe 因它而变旧"的说法。
#   * `*.md`                  -> 文档，任何构建规则都不读 -> 排除（见 NON_BUILD_SUFFIXES）。
# tests/test_run_all_stale_guard.py 有一条 census 用例：src/** 下出现没分类的后缀时会红，逼人来这里做决定。
NON_BUILD_SUFFIXES = (".md",)
BUILD_DESCRIPTION_NAMES = ("cmakelists.txt",)
BUILD_DESCRIPTION_SUFFIXES = (".cmake",)
NINJA_STAMP = "build.ninja"   # 相对 build_dir（调用方传进来的就是 <repo>/build）


def is_documentation(path):
    """任何构建规则都不会读的文件（*.md）—— 不参与陈旧判定。"""
    return path.lower().endswith(NON_BUILD_SUFFIXES)


def is_build_description(path):
    """构建描述（CMakeLists.txt / *.cmake）：跟 build/build.ninja 的 mtime 比，不跟 exe 比。"""
    low = path.lower()
    return os.path.basename(low) in BUILD_DESCRIPTION_NAMES or low.endswith(BUILD_DESCRIPTION_SUFFIXES)


def is_build_input(path):
    """会不会影响 mmdm.exe？文档不算，其余都算 —— 方向取 fail-safe（宁可让你重建）。"""
    return not is_documentation(path)


def newest_source_file(src_dir, predicate=None):
    """src/** 里 mtime 最新、且 predicate 为真的文件（递归），返回 (path, mtime)；没有则 (None, None)。"""
    if predicate is None:
        predicate = lambda _path: True   # noqa: E731 —— 默认"什么都算"
    newest_path = None
    newest_mtime = None
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if not predicate(path):
                continue
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            if newest_mtime is None or mtime > newest_mtime:
                newest_mtime = mtime
                newest_path = path
    return newest_path, newest_mtime


def check_stale_binary(mmdm, src_dir, build_dir=None):
    """被测 exe 是否旧于它的构建输入。

    判据（三类文件三种判法，见上面 NON_BUILD_SUFFIXES 那段注释）：
      * 源码/头 -> exe mtime 必须 >= 它；
      * 构建描述 -> 必须 <= build/build.ninja 的 mtime（= 已经被 configure 消费过）；
        没有 build.ninja 可比时（例如还没配过、或假仓库）退回跟 exe 比；
      * 文档（*.md）-> 完全不看。

    返回 (stale, reason, detail)；detail 是给日志/断言用的 dict。src 不存在/没有构建输入时**不拦**
    （那不是"旧"，是"这个树里没有可比的东西"），但仍然会打印出来。
    """
    if not os.path.isdir(src_dir):
        return False, "src 目录不存在，跳过陈旧检查", {"src_dir": src_dir, "checked": False}
    code_predicate = lambda path: is_build_input(path) and not is_build_description(path)   # noqa: E731
    code_path, code_mtime = newest_source_file(src_dir, code_predicate)
    desc_path, desc_mtime = newest_source_file(src_dir, is_build_description)
    if code_path is None and desc_path is None:
        return False, "src 目录里没有构建输入（只剩文档？），跳过陈旧检查", {
            "src_dir": src_dir, "checked": False}
    exe_mtime = os.path.getmtime(mmdm)
    stamp_path = os.path.join(build_dir, NINJA_STAMP) if build_dir else None
    stamp_mtime = None
    if stamp_path and os.path.isfile(stamp_path):
        try:
            stamp_mtime = os.path.getmtime(stamp_path)
        except OSError:
            stamp_mtime = None
    detail = {
        "src_dir": src_dir,
        "checked": True,
        "newest_src": code_path,
        "newest_src_mtime": code_mtime,
        "newest_description": desc_path,
        "newest_description_mtime": desc_mtime,
        "ninja_stamp": stamp_path if stamp_mtime is not None else None,
        "ninja_stamp_mtime": stamp_mtime,
        "exe_mtime": exe_mtime,
    }
    if code_path is not None and exe_mtime < code_mtime:
        reason = ("%s 比 src/ 里的源码/头还旧：exe mtime=%s < %s mtime=%s"
                  % (mmdm, fmt_time(exe_mtime), code_path, fmt_time(code_mtime)))
        return True, reason, detail
    if desc_path is not None:
        if stamp_mtime is None:
            if exe_mtime < desc_mtime:
                reason = ("%s 比构建描述还旧，而且没有 build/build.ninja 可比（还没 configure 过）："
                          "exe mtime=%s < %s mtime=%s"
                          % (mmdm, fmt_time(exe_mtime), desc_path, fmt_time(desc_mtime)))
                return True, reason, detail
        elif desc_mtime > stamp_mtime:
            reason = ("构建描述比 build/build.ninja 新（改了构建描述但还没 configure+build）："
                      "%s mtime=%s > %s mtime=%s"
                      % (desc_path, fmt_time(desc_mtime), stamp_path, fmt_time(stamp_mtime)))
            return True, reason, detail
    return False, ("src/ 里的构建输入都不比 exe 新（文档 *.md 不参与判定，构建描述已被 build.ninja 消费）："
                   "exe mtime=%s" % fmt_time(exe_mtime)), detail


def fmt_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


def skip_census(result):
    """skip 普查（票 01）：把 result.skipped 的**每一条**打出来（用例名 + 原因），不只给一个数。

    为什么要它：unittest 自己的 `OK (skipped=N)` 只有一个**数**。数变了没人知道少了/多了哪一条、
    为什么 —— 一条"没人看见的 skip"和一条"通过的用例"在日志里长得一样。所以每次跑完都逐条打印。
    **rc 语义不变**：skip 不是失败（rc 仍只由失败/出错决定），但它必须**被数出来**。
    每条 skip 的 reason 由抛它的地方给出；真值现场那几条的理由里带**它找过的所有候选路径**
    （见 tests/ground_truth.py 的 require()）。
    """
    skipped = list(getattr(result, "skipped", []) or [])
    lines = ["[SKIP-CENSUS] 跳过 %d 条（skip 不是失败；rc 仍只由失败/出错决定）" % len(skipped)]
    if not skipped:
        lines.append("[SKIP-CENSUS]   0 条：本机所有用例都真的跑了")
    for case, reason in skipped:
        flat = " ".join(str(reason).split())
        lines.append("[SKIP-CENSUS]   %s :: %s" % (case, flat))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="被测 mmdm 可执行文件（默认 <repo>/build/mmdm.exe）")
    ap.add_argument("--pattern", default="test_*.py", help="收集哪些测试模块")
    ap.add_argument("--list", action="store_true", help="只列出收集到的用例，不运行")
    ap.add_argument("--allow-stale-binary", action="store_true",
                    help="显式放行陈旧二进制（默认拒绝；只给明确知道自己在做什么的场景用）")
    args = ap.parse_args(argv)

    if not os.path.isdir(HERE):
        print("[FAIL] tests 目录不存在: %s" % HERE, file=sys.stderr)
        return 2

    mmdm = os.path.abspath(args.mmdm)
    if not args.list:
        if not os.path.isfile(mmdm):
            print("[FAIL] 找不到 mmdm: %s（先跑 tools\\build.bat）" % mmdm, file=sys.stderr)
            return 2
        # ---- 陈旧二进制守卫：直接跑本脚本也必须挡住"拿旧 exe 跑出假绿" ----
        stale, reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"),
                                                    os.path.join(ROOT, "build"))
        if stale:
            if args.allow_stale_binary:
                print("[WARN] 陈旧二进制：%s" % reason, file=sys.stderr)
                print("[WARN] --allow-stale-binary 已显式放行；下面的结论**不是**当前源码的结论。",
                      file=sys.stderr)
            else:
                print("[FAIL] 拒绝在陈旧二进制上跑测试：%s" % reason, file=sys.stderr)
                print("[FAIL] 请跑 tools\\test.bat（它先 build.bat 再跑本脚本；构建失败时一行 "
                      "Ran N tests 都不会有）。", file=sys.stderr)
                print("[INFO] 确有必要时才用 --allow-stale-binary 显式放行。", file=sys.stderr)
                return 2
        else:
            print("[INFO] 陈旧检查通过：%s" % reason)
    # 测试通过这个环境变量拿到被测 CLI，不猜路径。
    os.environ["MMDM_EXE"] = mmdm

    sys.path.insert(0, HERE)
    suite = unittest.defaultTestLoader.discover(HERE, pattern=args.pattern, top_level_dir=HERE)

    if args.list:
        names = []
        for group in suite:
            for case in group:
                names.append(str(case))
        print("\n".join(names))
        print("[INFO] %d 个用例" % len(names))
        return 0

    print("[INFO] mmdm = %s" % mmdm)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    n_run = result.testsRun
    n_bad = len(result.failures) + len(result.errors)
    # 票 01：skip 普查在**两种结局**下都要打印（失败时更需要知道哪些根本没跑）。
    for line in skip_census(result):
        print(line)
    if result.wasSuccessful():
        print("[OK] %d 个用例全部通过" % n_run)
        return 0
    print("[FAIL] %d 个用例，%d 个失败/出错" % (n_run, n_bad))
    return 1


if __name__ == "__main__":
    sys.exit(main())
