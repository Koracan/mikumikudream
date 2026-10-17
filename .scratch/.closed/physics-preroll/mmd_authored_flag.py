#!/usr/bin/env python3
"""Ask MMD itself which byte carries its per-keyframe physics flag.

Round trip, all inside one MMD process:
  1. load single-body-drop.pmx + a motion with ONE key on the physics bone 落下物 at frame 0
  2. menu 导出动作数据 -> MMD writes the motion back out with MMD's own writer
  3. optionally: select the physics bones (menu 物理 -> 选择物理影响的骨骼), toggle the
     per-keyframe physics flag (menu 物理 -> 物理帧开/关), export again
  4. scan both files: which byte of the 64 byte block did MMD change, and to what?

The exported files are the observation; diffing them answers "is byte 63 the flag" without
any guess about the byte's value.
"""
import argparse
import ctypes
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmd_drive as D          # noqa: E402
import vmd_tool                # noqa: E402

MMD_EXE = r"C:\Users\korac\Blender\MikuMikuDance\MikuMikuDance_CHS.exe"
MMD_DIR = os.path.dirname(MMD_EXE)
OUT_DIR = os.path.join(MMD_DIR, "out")


def drive_save_dialog(m, path, tag, log):
    """Type a path into the file dialog MMD opened and accept it."""
    t0 = time.time()
    d = None
    while time.time() - t0 < 30:
        time.sleep(0.5)
        d = m.dialog(title_substr="导出", timeout=0.3) or m.dialog(timeout=0.3)
        if d is not None and D.u32.IsWindowVisible(d):
            break
    if d is None:
        raise RuntimeError("no file dialog appeared for %s" % tag)
    log("%s: dialog %r" % (tag, D._text(d)))

    def rect_of(h):
        r = D.w.RECT()
        D.u32.GetWindowRect(h, ctypes.byref(r))
        return (r.left, r.top, r.right, r.bottom)

    combos = sorted((rect_of(k)[1], k) for k in D.descendants(d)
                    if D._cls(k) == "ComboBox" and D.u32.IsWindowVisible(k))
    btns = [(D._text(k), k) for k in D.descendants(d)
            if D._cls(k) == "Button" and D.u32.IsWindowVisible(k)]
    log("  combos=%s buttons=%s" % ([rect_of(k) for _, k in combos], [t for t, _ in btns]))
    ok = next((k for t, k in btns if t.startswith("保存") or t.startswith("确定")), None)
    if not combos or ok is None:
        raise RuntimeError("no file name field / ok button")
    D.focus_window(d)
    D.click_window(combos[0][1])
    D.select_all()
    D.key(0x2E)                    # VK_DELETE
    D.type_text(path)
    time.sleep(0.4)
    D.shot(d, os.path.join(os.path.dirname(path), "dialog_%s.png" % tag))
    for _ in range(6):
        if not D.u32.IsWindow(d):
            break
        D.click_window(ok)
        time.sleep(1.2)
        c = m.dialog(title_substr="确认", timeout=0.3)
        if c is not None:
            yes = next((k for k in D.descendants(c) if D._cls(k) == "Button"
                        and D._text(k).startswith("是")), None)
            if yes:
                D.click_window(yes)
            time.sleep(0.8)
    return d


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--motion", required=True, help="input VMD (one key on 落下物 at frame 0)")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mark-physics-frame", action="store_true",
                    help="also select the physics bones and toggle 物理帧开/关 before exporting")
    ap.add_argument("--tag", default="roundtrip")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)
    logf = open(os.path.join(args.out, "authored.log"), "a", encoding="utf-8")

    def log(msg):
        line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    subprocess.run(["taskkill", "/F", "/IM", os.path.basename(MMD_EXE)], capture_output=True)
    rec = {}
    m = D.MMD(MMD_EXE).launch()
    log("pid %d" % m.proc.pid)
    try:
        m.drop([os.path.abspath(args.model)])
        time.sleep(3.0)
        m.dismiss_messagebox(timeout=8)
        time.sleep(1.0)
        m.drop([os.path.abspath(args.motion)])
        time.sleep(3.0)
        m.dismiss_messagebox(timeout=2)
        m.command("physics_always_on")
        time.sleep(1.0)
        m.command("physics_always_on")
        time.sleep(1.5)

        if args.mark_physics_frame:
            log("selecting the physics-affected bones (menu 273)")
            m.command("physics_select_affected_bones")
            time.sleep(1.5)
            log("toggling the per-keyframe physics flag (menu 275)")
            m.command("physics_frame_toggle")
            time.sleep(1.5)
            rec["marked"] = True

        path = os.path.join(OUT_DIR, "authored_%s.vmd" % args.tag)
        if os.path.exists(path):
            os.remove(path)
        log("exporting the motion to %s" % path)
        started = time.time()
        m.command("export_motion")
        lock = D.DesktopLock()
        if not lock.acquire(log):
            raise RuntimeError("desktop lock busy: no real input taken")
        try:
            drive_save_dialog(m, path, args.tag, log)
        finally:
            lock.release(log)
        time.sleep(2.0)
        # The typed path is not reliable: the shell's IME rewrites the ASCII
        # separators into full width characters, so MMD can land the file under a
        # mangled name in whatever folder the dialog was showing.  Take whatever new
        # *.vmd appeared since we started, wherever it is.
        fresh = []
        for root in (OUT_DIR, MMD_DIR, os.path.abspath(os.path.join(args.out, "..", ".."))):
            for dirpath, _dirnames, filenames in os.walk(root):
                for name in filenames:
                    if not name.lower().endswith(".vmd"):
                        continue
                    full = os.path.join(dirpath, name)
                    try:
                        if os.path.getmtime(full) >= started - 1:
                            fresh.append(full)
                    except OSError:
                        pass
        rec["fresh_vmd_candidates"] = fresh
        log("fresh vmd files: %s" % fresh)
        dst = os.path.join(args.out, "MMD-authored-%s.vmd" % args.tag)
        if fresh:
            newest = max(fresh, key=os.path.getmtime)
            shutil.copyfile(newest, dst)
            rec["exported_source"] = newest
            rec["exported"] = dst
            rec["exported_sha256"] = hashlib.sha256(open(dst, "rb").read()).hexdigest()
            rec["byte63"] = {str(b.frame): b.flag for b in vmd_tool.read(dst).bones}
            log("kept %s -> %s (sha256 %s)" % (newest, dst, rec["exported_sha256"]))
        rec["windows"] = [(D._cls(h), D._text(h)) for h in D.top_windows()
                          if D._pid(h) == m.proc.pid]
    finally:
        rec["exit"] = None
        m.close()
        subprocess.run(["taskkill", "/F", "/IM", os.path.basename(MMD_EXE)], capture_output=True)
    json.dump(rec, open(os.path.join(args.out, "authored_%s.json" % args.tag), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=2)
    log("done %s" % json.dumps(rec, ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
