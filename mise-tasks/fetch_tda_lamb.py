#!/usr/bin/env python
#MISE description="Fetch tda/miku.pmx and lamb/lamb-long.vmd by hand (interactive)"
"""两份资产不许再分发，只能人自己从网页取回，所以 setup 里没有它们：这个任务打印要去的网站，等人把两个 .zip
放进 .local/，然后解包、改名、核开头几个字节。认谁是谁看包里有什么（.pmx / .vmd），不看 .zip 的文件名。

人在别的终端里下载，所以每按一次 Enter 就复查一遍；两个落点都已经在时一个提示都不问（重跑是安全的）。

退出码：0 绿 / 1 用法 / 2 stdin 结束了（没有人回答）/ 3 用户退出 / 4 建不了 .local /
        5 有两个 .zip 都像同一份资产 / 6 解包或改名失败 / 7 落下的字节不是那份格式。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tools.assets import external_assets  # noqa: E402

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_NO_ANSWER = 2
EXIT_QUIT = 3
EXIT_LOCAL = 4
EXIT_AMBIGUOUS = 5
EXIT_UNPACK = 6
EXIT_FORMAT = 7


def fail(message):
    print("[FAIL] " + message, file=sys.stderr)


def announce(local):
    print("[INFO] two assets this machine needs cannot be fetched by a task: neither may be redistributed, "
          "so every machine downloads its own copy")
    for asset in external_assets.ASSETS:
        print("[INFO] %s: %s" % (asset.label, asset.url))
        if asset.password_url:
            print("[INFO]     its download password is in the description of %s" % asset.password_url)
        print("[INFO]     the archive carries %s, renamed to %s/%s"
              % (asset.member, asset.sub, asset.final_name))
    print("[INFO] the whole folder is unpacked, so the model keeps its textures next to it")
    print("[INFO] put both .zip files in %s: their names do not matter, and the task unpacks them itself"
          % local)


def ask(local):
    print("[?] press Enter once both .zip files are in %s, or q to quit: " % local, end="")
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        return None
    return line.strip()


def main(argv=None):
    sys.stdout.reconfigure(line_buffering=True)
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        fail("usage: fetch_tda_lamb.py (it takes no arguments; it asks when to go on)")
        return EXIT_USAGE

    local = external_assets.local_dir(ROOT)
    print("[INFO] .local root: %s" % local)
    if not external_assets.missing(ROOT):
        for asset in external_assets.ASSETS:
            print("[OK] %s is already placed" % external_assets.placed_path(asset, ROOT))
        return EXIT_OK
    announce(local)
    try:
        os.makedirs(local, exist_ok=True)
    except OSError as exc:
        fail("cannot create %s: %s" % (local, exc))
        return EXIT_LOCAL

    while True:
        pending = external_assets.missing(ROOT)
        if not pending:
            break
        found, unknown, broken = external_assets.archives(local)
        for _path, why in broken:
            print("[WARN] %s" % why)
        for path in unknown:
            print("[INFO] %s carries neither a .pmx nor a .vmd" % path)
        for asset in pending:
            paths = found.get(asset.key, [])
            if len(paths) > 1:
                fail("%s: %d .zip files carry it (%s); keep exactly one of them"
                     % (asset.label, len(paths), ", ".join(paths)))
                return EXIT_AMBIGUOUS
            if not paths:
                continue
            try:
                final = external_assets.install(paths[0], asset, ROOT)
            except external_assets.FormatError as exc:
                fail("%s; nothing usable was placed" % exc)
                return EXIT_FORMAT
            except external_assets.AssetError as exc:
                fail(str(exc))
                return EXIT_UNPACK
            print("[INFO] %s <- %s" % (final, paths[0]))
        pending = external_assets.missing(ROOT)
        if not pending:
            continue
        for asset in pending:
            placed = external_assets.placed_path(asset, ROOT)
            if os.path.isfile(placed):
                print("[INFO] %s does not begin with %r, so it counts as missing and is replaced "
                      "once its .zip is in %s" % (placed, asset.magic, local))
            else:
                print("[INFO] still missing: %s -- no .zip in %s carries a %s"
                      % (placed, local, asset.suffix))
        line = ask(local)
        if line is None:
            fail("stdin ended, so nobody confirmed the .zip file(s) were placed; nothing else was unpacked")
            return EXIT_NO_ANSWER
        if line.lower() in ("q", "quit"):
            print("[INFO] quit; nothing else was unpacked")
            return EXIT_QUIT

    for asset in external_assets.ASSETS:
        print("[OK] %s" % external_assets.placed_path(asset, ROOT))
    print("[OK] both assets are in place; the .zip files are still in %s" % local)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
