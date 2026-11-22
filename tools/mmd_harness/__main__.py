# -*- coding: utf-8 -*-
"""命令行入口（python -m mmd_harness <子命令>）。

子命令（各有自己的 --help）：
  doctor         解析并报告一份安装：身份、可用性、候选表
  menu           起一次 MMD，dump 活着的菜单栏，菜单 id 只从这里读
  fixture        生成合成夹具到指定的工作目录
  install-check  部署采集器、立刻逐字节还原并打印哈希表（不需要 MMD）
  run            跑完一个 case，产物是 run.json + oracle.jsonl + provenance.json
  oracle         读 oracle.jsonl：一根骨的轨迹 / 一帧区间 / 摘要
  lock           拿桌面锁，供演示或当 selftest 的子进程
  lock-selftest  验证第二条路会等，以及放锁后立刻能拿到

退出码：0 成功；1 跑失败；2 安装解析不了；3 lock-selftest 的子进程没拿到锁（它应该没拿到）。
"""
import argparse
import json
import os
import subprocess
import sys
import time

from . import desktop_lock as DL
from . import fixtures as F
from . import install as I
from . import mmd as M
from . import oracle as O
from . import runner as R
from . import vmd as V
from . import win32 as W

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_INSTALL = 2
EXIT_LOCK_BUSY = 3


def _log(message):
    print("[mmd-harness] %s" % message, flush=True)


def _dump(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def cmd_doctor(args):
    try:
        install = I.resolve(args.install)
    except I.InstallError as exc:
        print("[RED] %s" % exc)
        return EXIT_INSTALL
    print("[OK] the MMD install: %s" % install.root)
    _dump({"identity": install.identity(),
           "exe": install.exe,
           "scripts": install.scripts,
           "settings_ini": install.settings_ini,
           "out": install.out,
           "deploy_problems": install.deploy_problems(),
           "dpi": W.dpi_report(),
           "env_var": I.ENV_VAR,
           "search_order": [root for _label, root in I.candidates()]})
    return EXIT_OK


def cmd_menu(args):
    try:
        install = I.resolve(args.install)
    except I.InstallError as exc:
        print("[RED] %s" % exc)
        return EXIT_INSTALL
    mmd = M.MMD(install.exe, log=_log)
    try:
        mmd.launch()
        for line in mmd.menu_lines():
            print(line)
    finally:
        mmd.kill()
    return EXIT_OK


def cmd_fixture(args):
    try:
        info = F.write_fixture(args.out, name=args.name, bone=args.bone, frames=args.frames,
                               pos=tuple(args.pos), flag=args.flag)
    except ValueError as exc:
        print("[RED] %s" % exc)
        return EXIT_FAIL
    _dump({"fixture": info, "shape": F.describe(),
           "byte63_histogram": V.flag_histogram(info["path"])})
    return EXIT_OK


def cmd_install_check(args):
    try:
        install = I.resolve(args.install)
    except I.InstallError as exc:
        print("[RED] %s" % exc)
        return EXIT_INSTALL
    bad = install.deploy_problems()
    if bad:
        print("[RED] this install cannot take the deployment:\n  - " + "\n  - ".join(bad))
        return EXIT_INSTALL
    dep = I.Deployment(install, _log)
    try:
        dep.replace_file(os.path.join(install.scripts, I.COLLECTOR_FILENAME),
                         os.path.join(I.REPO_ROOT, "scripts", I.COLLECTOR_FILENAME))
        dep.replace_file(os.path.join(install.scripts, I.HASHING_FILENAME),
                         os.path.join(I.REPO_ROOT, "tools", I.HASHING_FILENAME))
        dep.replace(os.path.join(install.scripts, I.CONFIG_FILENAME),
                    I.config_bytes(I.collector_config(args.out or install.out, "install-check",
                                                      args.model or "x.pmx",
                                                      args.motion or "x.vmd",
                                                      {"physics_enabled": True}, "harness",
                                                      "install-check: only check the deploy/restore")))
        ini = open(install.settings_ini, "rb").read()
        dep.replace(install.settings_ini, I.patch_plugin_ini(ini, {
            "ScriptName": I.COLLECTOR_FILENAME, "StartFrame": "0", "EndFrame": "30",
            "ScriptCallSetting": "1", "ExportFPS": "30"}))
    finally:
        dep.restore()
    table = dep.hash_table()
    bad = dep.verify()
    _dump({"hash_table": table, "mismatches": bad, "restored": not bad})
    for path in bad:
        print("[RED] not restored: %s" % path)
    return EXIT_OK if not bad else EXIT_FAIL


def cmd_run(args):
    if args.project and (args.model or args.motion or args.generate_fixture):
        print("[RED] --project opens one project file that carries its own model and motion, so it cannot come with --model / --motion / --generate-fixture: give either the project, or the model and motion pair")
        return EXIT_FAIL
    if args.generate_fixture:
        info = F.write_fixture(os.path.join(args.out, "fixture"), name="mmd-harness-fixture",
                               bone=args.bone or "faller", frames=args.end + 1)
        args.model, args.motion = info["pmx"], info["path"]
        _log("the fixtures were generated: %s / %s" % (args.model, args.motion))
    if not args.project and (not args.model or not args.motion):
        print("[RED] either give --model and --motion, or give --project, or give --generate-fixture (build the sample model on the spot)")
        return EXIT_FAIL
    spec = R.CaseSpec(case=args.case, model=args.model, motion=args.motion, out_dir=args.out,
                      install=args.install, physics=args.physics, start=args.start, end=args.end,
                      fps=args.fps, hard_reset=args.hard_reset, reset_bodies=args.reset_bodies,
                      play=args.play, bone=args.bone, note=args.note, operator=args.operator,
                      export_timeout=args.export_timeout, collector_timeout=args.collector_timeout,
                      lock_timeout=args.lock_timeout, screenshots=not args.no_screenshots,
                      project=args.project)
    given = [spec.project] if spec.project else [spec.model, spec.motion]
    for path in given:
        if not os.path.isfile(path):
            print("[RED] there is no %s (--model / --motion / --project must be real files; use --generate-fixture for the self-proof)" % path)
            return EXIT_FAIL
    os.makedirs(spec.out_dir, exist_ok=True)
    log = R.make_log(os.path.join(spec.out_dir, "run.log"))
    if spec.project:
        log("=== case %s project=%s physics=%s ===" % (spec.case, spec.project, spec.physics))
    else:
        log("=== case %s model=%s motion=%s physics=%s ==="
            % (spec.case, spec.model, spec.motion, spec.physics))
    try:
        rec = R.run_case(spec, log)
    except I.InstallError as exc:
        print("[RED] %s" % exc)
        return EXIT_INSTALL
    finally:
        log.handle.close()
    path = R.write_run_json(rec, spec.out_dir)
    summary = {"run_json": path, "ok": rec.get("ok"), "rows": rec["oracle"]["rows"],
               "install_restored": rec.get("install_restored"),
               "collector_sha256": (rec.get("collector") or {}).get("deployed_sha256"),
               "aborted": rec.get("aborted")}
    if rec.get("readouts"):
        summary["readouts"] = {k: rec["readouts"][k] for k in
                               ("bone", "x_all_the_same", "y_at_first", "y_at_last")}
    _dump(summary)
    print("[%s] %s" % ("OK" if rec.get("ok") else "FAIL", path))
    return EXIT_OK if rec.get("ok") else EXIT_FAIL


def cmd_oracle(args):
    data = O.Oracle.load(args.file)
    if args.summary:
        _dump(O.summarize(data, args.bone or (data.bones() or [None])[0]))
        return EXIT_OK
    if not args.bone:
        print("[RED] --bone is required (the ones in this file are: %r)" % (data.bones()[:20],))
        return EXIT_FAIL
    frames = (args.start, args.end) if args.end is not None else None
    if args.start is not None and args.end is None:
        frames = [args.start]
    if args.mode == "window":
        _dump({str(f): {b: list(m) for b, m in data.window(args.start or 0, args.end or 0,
                                                           [args.bone]).get(f, {}).items()}
               for f in sorted(data.window(args.start or 0, args.end or 0, [args.bone]))})
    else:
        _dump({"file": data.path, "bone": args.bone, "layout": data.layout,
               "axis": args.axis, "frames": [data.frame_range()],
               "trajectory": data.trajectory(args.bone, axis=args.axis, frames=frames)})
    return EXIT_OK


def _lock_report(lock, extra=None):
    out = lock.report()
    if extra:
        out.update(extra)
    return out


def cmd_lock(args):
    lock = DL.DesktopLock(log=lambda m: print("[lock] %s" % m, flush=True))
    got = lock.acquire(timeout=args.wait_seconds)
    report = _lock_report(lock, {"pid": os.getpid()})
    if got and args.hold_seconds:
        time.sleep(args.hold_seconds)
    if got:
        lock.release()
        report["released"] = True
    print(json.dumps(report, ensure_ascii=False))
    return EXIT_OK if got else EXIT_LOCK_BUSY


def cmd_lock_selftest(args):
    module = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    child = [sys.executable, "-m", "mmd_harness", "lock",
             "--wait-seconds", str(args.wait_seconds)]
    env = dict(os.environ)
    env["PYTHONPATH"] = module + os.pathsep + env.get("PYTHONPATH", "")

    mine = DL.DesktopLock(log=lambda m: print("[parent] %s" % m, flush=True))
    if not mine.acquire(timeout=args.wait_seconds):
        print("[RED] the selftest could not even take the first lock")
        return EXIT_FAIL
    print("[parent] got the lock pid=%d (after %d waits)" % (os.getpid(), mine.waits))
    try:
        second = subprocess.run(child, capture_output=True, text=True, env=env, timeout=120)
        print("[child] exit=%d" % second.returncode)
        print(second.stdout.strip())
        if second.stderr.strip():
            print(second.stderr.strip())
        waited = '"waits"' in second.stdout and '"acquired": false' in second.stdout
        verdict_wait = (second.returncode == EXIT_LOCK_BUSY and waited)
    finally:
        mine.release()
    third = subprocess.run(child + ["--hold-seconds", "0"], capture_output=True, text=True,
                           env=env, timeout=120)
    print("[child-after-release] exit=%d" % third.returncode)
    print(third.stdout.strip())
    verdict_take = third.returncode == EXIT_OK and '"acquired": true' in third.stdout
    _lock_report(mine, {"second_waited_not_stole": verdict_wait, "third_acquired": verdict_take})
    print("[%s] the second path waited and did not steal=%s; right after releasing it got it=%s"
          % ("OK" if (verdict_wait and verdict_take) else "RED", verdict_wait, verdict_take))
    return EXIT_OK if (verdict_wait and verdict_take) else EXIT_FAIL


def build_parser():
    ap = argparse.ArgumentParser(prog="mmd_harness", description="a library and a CLI that drive a real MMD unattended")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_install(p):
        p.add_argument("--install", default=None,
                       help="the MMD install directory (the environment variable %s works too). **explicitly given but unusable = RED, no fallback**"
                            % I.ENV_VAR)

    p = sub.add_parser("doctor", help="resolve and report one install")
    add_install(p)
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("menu", help="start MMD and dump its live menu bar")
    add_install(p)
    p.set_defaults(fn=cmd_menu)

    p = sub.add_parser("fixture", help="generate the synthetic fixtures (never writes into assets/)")
    p.add_argument("--out", required=True, help="write into this working directory")
    p.add_argument("--name", default="mmd-harness-fixture")
    p.add_argument("--bone", default="faller")
    p.add_argument("--frames", type=int, default=31)
    p.add_argument("--pos", type=float, nargs=3, default=[1.0, 4.0, 0.0])
    p.add_argument("--flag", type=int, default=0, help="the 63rd byte of the interpolation block")
    p.set_defaults(fn=cmd_fixture)

    p = sub.add_parser("install-check", help="only check the deploy/restore (no MMD needed)")
    add_install(p)
    p.add_argument("--out", default=None)
    p.add_argument("--model", default=None)
    p.add_argument("--motion", default=None)
    p.set_defaults(fn=cmd_install_check)

    p = sub.add_parser("run", help="run one case from beginning to end")
    add_install(p)
    p.add_argument("--case", required=True)
    p.add_argument("--model", default=None)
    p.add_argument("--motion", default=None)
    p.add_argument("--project", default=None,
                   help="open this .pmm with MMD's own open-project command (menu 205) instead of dropping a model and a motion")
    p.add_argument("--generate-fixture", action="store_true",
                   help="without --model/--motion, generate the synthetic fixtures on the spot (written into <out>/fixture)")
    p.add_argument("--out", required=True)
    p.add_argument("--physics", choices=["on", "off"], default="on")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--end", type=int, default=30)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--hard-reset", action="store_true")
    p.add_argument("--reset-bodies", action="store_true")
    p.add_argument("--play", action="store_true")
    p.add_argument("--bone", default=None, help="write its trajectory into the readouts of run.json")
    p.add_argument("--note", default="")
    p.add_argument("--operator", default="mmd_harness")
    p.add_argument("--export-timeout", type=float, default=45.0)
    p.add_argument("--collector-timeout", type=float, default=420.0)
    p.add_argument("--lock-timeout", type=float, default=900.0)
    p.add_argument("--no-screenshots", action="store_true")
    p.set_defaults(fn=cmd_run)

    p = sub.add_parser("oracle", help="read oracle.jsonl")
    p.add_argument("file")
    p.add_argument("--bone")
    p.add_argument("--axis", choices=["x", "y", "z"], default=None)
    p.add_argument("--start", type=int, default=None)
    p.add_argument("--end", type=int, default=None)
    p.add_argument("--mode", choices=["trajectory", "window"], default="trajectory")
    p.add_argument("--summary", action="store_true")
    p.set_defaults(fn=cmd_oracle)

    p = sub.add_parser("lock", help="take the desktop lock once (also used as a selftest subprocess)")
    p.add_argument("--wait-seconds", type=float, default=60.0)
    p.add_argument("--hold-seconds", type=float, default=0.0)
    p.set_defaults(fn=cmd_lock)

    p = sub.add_parser("lock-selftest", help="prove that the second path waits and gets it right after the lock is released")
    p.add_argument("--wait-seconds", type=float, default=6.0)
    p.set_defaults(fn=cmd_lock_selftest)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
