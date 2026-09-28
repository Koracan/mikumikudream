#!/usr/bin/env python3
"""测试入口：按 glob 收集 tests/test_*.py 并用 unittest 跑。

唯一的测试缝是 CLI（plan §7）：测试只通过 subprocess 跑 mmdm，断言退出码与 stdout/stderr。

**陈旧二进制守卫（D3）**：直接跑本脚本时，若被测的 `build/mmdm.exe` 比 `src/**` 里最新的**构建输入**还旧，
默认**拒绝运行**（rc=2）并提示跑 `tools\\test.bat`。理由：`tools\\test.bat` 先 build 再跑，
构建失败时连一行 `Ran N tests` 都不会有；而**直接跑本脚本**是"拿旧 exe 跑出假绿"的唯一入口。
`src/**` 下的 `*.md` **不算构建输入**（文档永远不进二进制；否则改一句 README 就会永久卡住入口：
ninja 认为 "no work to do"、exe 的 mtime 不会变）。特殊情况可用 `--allow-stale-binary` 显式放行（会打 WARN）。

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


# 只算"能进二进制"的文件：src/ 下的 Markdown（README/笔记）永远不被编译，
# 却会因为 mtime 更新把整个测试入口卡住（实测：改 src/io/README.md 之后 tools\test.bat
# 永远过不去，因为 ninja 认为"no work to do"、exe 的 mtime 不会变）。
NON_BUILD_SUFFIXES = (".md",)


def is_build_input(path):
    """这个文件会不会被编进 mmdm.exe？文档不算（否则改 README 就永久卡住测试入口）。"""
    return not path.lower().endswith(NON_BUILD_SUFFIXES)


def newest_source_file(src_dir):
    """src/** 里 mtime 最新的**构建输入**文件（递归），返回 (path, mtime)；没有则 (None, None)。

    跳过 NON_BUILD_SUFFIXES（src/**/*.md）：文档不进二进制，不该把测试入口判成"陈旧"。
    """
    newest_path = None
    newest_mtime = None
    for dirpath, _dirnames, filenames in os.walk(src_dir):
        for name in filenames:
            path = os.path.join(dirpath, name)
            if not is_build_input(path):
                continue
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            if newest_mtime is None or mtime > newest_mtime:
                newest_mtime = mtime
                newest_path = path
    return newest_path, newest_mtime


def check_stale_binary(mmdm, src_dir):
    """被测 exe 是否旧于 src/** 里最新的文件。

    返回 (stale, reason, detail)；detail 是给日志/断言用的 dict。src 不存在或为空时**不拦**
    （那不是"旧"，是"这个树里没有源码可比"），但仍然会打印出来。
    """
    if not os.path.isdir(src_dir):
        return False, "src 目录不存在，跳过陈旧检查", {"src_dir": src_dir, "checked": False}
    newest_path, newest_mtime = newest_source_file(src_dir)
    if newest_path is None:
        return False, "src 目录是空的，跳过陈旧检查", {"src_dir": src_dir, "checked": False}
    exe_mtime = os.path.getmtime(mmdm)
    detail = {
        "src_dir": src_dir,
        "checked": True,
        "newest_src": newest_path,
        "newest_src_mtime": newest_mtime,
        "exe_mtime": exe_mtime,
    }
    if exe_mtime < newest_mtime:
        reason = ("%s 比 src/ 里最新的文件还旧：exe mtime=%s < %s mtime=%s"
                  % (mmdm, fmt_time(exe_mtime), newest_path, fmt_time(newest_mtime)))
        return True, reason, detail
    return False, ("%s 不比 src/ 里最新的文件旧：exe mtime=%s >= %s mtime=%s"
                   % (mmdm, fmt_time(exe_mtime), newest_path, fmt_time(newest_mtime))), detail


def fmt_time(seconds):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(seconds))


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
        stale, reason, detail = check_stale_binary(mmdm, os.path.join(ROOT, "src"))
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
    if result.wasSuccessful():
        print("[OK] %d 个用例全部通过" % n_run)
        return 0
    print("[FAIL] %d 个用例，%d 个失败/出错" % (n_run, n_bad))
    return 1


if __name__ == "__main__":
    sys.exit(main())
