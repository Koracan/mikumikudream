#!/usr/bin/env python3
"""测试入口：按 glob 收集 tests/test_*.py 并用 unittest 跑。

唯一的测试缝是 CLI（plan §7）：测试只通过 subprocess 跑 mmdm，断言退出码与 stdout/stderr。

用法（PATH 上的 python 是坏的 mise shim，请用真解释器，或直接 cmd /c tools\test.bat）：
  <python> tests/run_all.py [--mmdm <mmdm.exe>] [--pattern test_*.py] [--list]
退出码：0 = 全绿；1 = 有测试失败；2 = 环境/参数错误。
"""
import argparse
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mmdm", default=os.path.join(ROOT, "build", "mmdm.exe"),
                    help="被测 mmdm 可执行文件（默认 <repo>/build/mmdm.exe）")
    ap.add_argument("--pattern", default="test_*.py", help="收集哪些测试模块")
    ap.add_argument("--list", action="store_true", help="只列出收集到的用例，不运行")
    args = ap.parse_args(argv)

    if not os.path.isdir(HERE):
        print("[FAIL] tests 目录不存在: %s" % HERE, file=sys.stderr)
        return 2

    mmdm = os.path.abspath(args.mmdm)
    if not args.list and not os.path.isfile(mmdm):
        print("[FAIL] 找不到 mmdm: %s（先跑 tools\build.bat）" % mmdm, file=sys.stderr)
        return 2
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
