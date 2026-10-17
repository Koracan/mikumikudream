"""Ticket 09 -- collect the marker-bone (PMX 0x1000 / deform_after_physics) runs.

This is ticket 08's own runner (.scratch/physics-preroll/run_08_mmd_flag.py), unchanged in
substance: the same mmd_drive.drop() load sequence (real DROPFILES built with GlobalAlloc in
THIS process and posted to MMD's main window), the same model-info dismissal, the same
install/restore of the collection scripts, and the same real-input AVI export path under the
desktop lock. Only two paths differ from ticket 08's copy:

  MMDM_MMD_DIR  default C:\\Users\\korac\\Blender\\MikuMikuDance-t09   (the private copy)
  MMDM_REPO     default the repo root                                    (collector sources)

Usage (from .scratch/physics-preroll/):
  python make_marker_fixtures.py
  python run_09_marker_bone.py --case marker-m2-rot \\
      --model <...>/fixtures/marker-m2.pmx \\
      --vmd   <...>/probe-marker-marker-m2.vmd \\
      --out   <...>/out/t09-marker-m2-rot \\
      --physics on --reset-bodies --start 0 --end 60 --timeout 400 --export-timeout 45

One invocation = one fresh MikuMikuDance process. The observation is the per-frame bone world
matrix stream the (already existing) MMDBridge collector writes to <out>/oracle.jsonl.
"""
#!/usr/bin/env python3
"""Ticket 08 (reused) -- observe what real MikuMikuDance does with keys on a physics bone
and with byte 63 of their 64 byte interpolation block.

One invocation = one MMD run.  A fresh MMD process per case, so no physical state
is inherited from the previous case.  Everything the run touches outside this
worktree is backed up and restored byte for byte:

  <MMD>/mmdbridge_scripts/mmd_oracle_collect.py      (replaced, restored)
  <MMD>/mmdbridge_scripts/hashing.py                 (added,   removed)
  <MMD>/mmdbridge_scripts/mmd_oracle_collect.config.json (replaced, restored)
  <MMD>/mmdbridge_settings/<exe>.ini                 (replaced, restored)

Usage:
  python run_08_mmd_flag.py --case dense-flag0 --vmd <path.vmd> --model <path.pmx> \
      --physics on --reset-bodies --start 0 --end 30 [--json run.json]

The observation itself is the bone world matrix stream the (already existing)
MMDBridge collector writes to <out>/oracle.jsonl during the AVI export.
"""
import argparse
import ctypes
import datetime
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mmd_drive as D  # noqa: E402

MMD_DIR = os.environ.get("MMDM_MMD_DIR", r"C:\Users\korac\Blender\MikuMikuDance-t09")
MMD_EXE = os.path.join(MMD_DIR, "MikuMikuDance_CHS.exe")
MMD_NAME = os.path.basename(MMD_EXE)
SCRIPTS = os.path.join(MMD_DIR, "mmdbridge_scripts")
SETTINGS_INI = os.path.join(MMD_DIR, "mmdbridge_settings", MMD_NAME + ".ini")
OUT_DIR_MMD = os.path.join(MMD_DIR, "out")

REPO = os.environ.get("MMDM_REPO", r"D:\Koracan\source\cpp\mikumikudream")
COLLECTOR_SRC = os.path.join(REPO, "scripts", "mmd_oracle_collect.py")
HASHING_SRC = os.path.join(REPO, "tools", "hashing.py")


# ---------------------------------------------------------------- file install
class Install(object):
    """Copy collection scripts in, and put the installation back exactly as found."""

    def __init__(self, log):
        self.log = log
        self.backups = {}     # path -> bytes or None (None = did not exist)
        self.created = []

    def _remember(self, path):
        if path in self.backups:
            return
        self.backups[path] = open(path, "rb").read() if os.path.exists(path) else None

    def replace(self, path, data):
        self._remember(path)
        with open(path, "wb") as fh:
            fh.write(data)
        self.log("installed %s (%d bytes)" % (path, len(data)))

    def drop(self, path):
        self._remember(path)
        self.created.append(path)
        self.log("removed  %s" % path)

    def restore(self):
        for path, blob in self.backups.items():
            if blob is None:
                if os.path.exists(path):
                    os.remove(path)
                    self.log("restored %s (removed: it did not exist before)" % path)
            else:
                with open(path, "wb") as fh:
                    fh.write(blob)
                self.log("restored %s (%d bytes)" % (path, len(blob)))


def patch_plugin_ini(text, script_name, start, end, fps, call_setting):
    """The MMDBridge plugin settings live in a UTF-16 INI under [Settings]."""
    keys = {"ScriptName": script_name, "StartFrame": str(start), "EndFrame": str(end),
            "ScriptCallSetting": str(call_setting), "ExportFPS": str(fps)}
    lines = text.split("\r\n")
    out, in_settings, seen = [], False, set()
    for line in lines:
        if line.startswith("[") and line.endswith("]"):
            in_settings = (line == "[Settings]")
            out.append(line)
            continue
        if in_settings and "=" in line:
            k = line.split("=", 1)[0]
            if k in keys:
                out.append("%s=%s" % (k, keys[k]))
                seen.add(k)
                continue
        out.append(line)
    missing = [k for k in keys if k not in seen]
    if missing:
        raise RuntimeError("plugin ini has no [Settings] key(s): %s" % ", ".join(missing))
    return "\r\n".join(out)


def read_plugin_settings(path):
    raw = open(path, "rb").read()
    text = raw.decode("utf-16")
    got = {}
    for line in text.split("\r\n"):
        if "=" in line and not line.startswith("["):
            k, v = line.split("=", 1)
            got[k] = v
    return got


# ---------------------------------------------------------------- the run
def menu_state(m, name_or_id):
    """(text, state flags) of a menu item, addressed by command id."""
    cid = D.MENU[name_or_id] if isinstance(name_or_id, str) else name_or_id
    hmenu = D.u32.GetMenu(m.hwnd)
    # walk every popup looking for the id
    for i in range(D.u32.GetMenuItemCount(hmenu)):
        sub = D.u32.GetSubMenu(hmenu, i)
        if not sub:
            continue
        for j in range(D.u32.GetMenuItemCount(sub)):
            b = __import__("ctypes").create_unicode_buffer(128)
            D.u32.GetMenuStringW(sub, j, b, 128, 0x400)
            if D.u32.GetMenuItemID(sub, j) == cid:
                return b.value, D.u32.GetMenuState(sub, j, 0x400)
    return None, None


def dump_menu_states(m, ids):
    return {str(i): menu_state(m, i) for i in ids}


PHYSICS_IDS = [269, 265, 270, 272, 271]


def new_avi_files(before):
    return sorted(set(os.listdir(OUT_DIR_MMD)) - set(before))


def run_case(args, log):
    rec = {"case": args.case, "started": datetime.datetime.now().isoformat(timespec="seconds")}
    os.makedirs(args.out, exist_ok=True)
    install = Install(log)
    try:
        # ---- install collection scripts -------------------------------------
        install.replace(os.path.join(SCRIPTS, "mmd_oracle_collect.py"), open(COLLECTOR_SRC, "rb").read())
        install.replace(os.path.join(SCRIPTS, "hashing.py"), open(HASHING_SRC, "rb").read())
        config = {
            "output_dir": os.path.abspath(args.out),
            "sample": args.case,
            "model_path": os.path.abspath(args.model),
            "motion_path": os.path.abspath(args.vmd),
            "objects": [0],
            "bones": "all",
            "matrix_layout": "dump_bones",
            "vertices": "none",
            "vertex_buffers": "all",
            "switches": {"physics_enabled": args.physics == "on", "morph_weights": 0,
                         "ik_tracks": "untouched"},
            "operator": "ticket-08 automated run (win32 messages, no human at the keyboard)",
            "mmdbridge_version": "1.2.4",
            "mmd_version": "MikuMikuDance v9.32 x64 (MMDBridge build)",
            "physics_reset": bool(args.reset_bodies),
            "notes": (args.note or "") + "\nautomation: .scratch/physics-preroll/run_08_mmd_flag.py case=%s" % args.case,
        }
        install.replace(os.path.join(SCRIPTS, "mmd_oracle_collect.config.json"),
                        json.dumps(config, ensure_ascii=False, indent=2).encode("utf-8"))

        # ---- plugin settings -------------------------------------------------
        ini_raw = open(SETTINGS_INI, "rb").read()
        ini_text = ini_raw.decode("utf-16")
        patched = patch_plugin_ini(ini_text, "mmd_oracle_collect.py", args.start, args.end, 30, 1)
        install.replace(SETTINGS_INI, patched.encode("utf-16"))
        rec["plugin_settings"] = {k: v for k, v in read_plugin_settings(SETTINGS_INI).items()
                                  if k in ("ScriptName", "StartFrame", "EndFrame", "ScriptCallSetting", "ExportFPS")}

        before_avi = set(os.listdir(OUT_DIR_MMD))
        subprocess.run(["taskkill", "/F", "/IM", MMD_NAME], capture_output=True)

        m = D.MMD(MMD_EXE).launch()
        rec["mmd_pid"] = m.proc.pid
        log("MMD launched pid=%d hwnd=%s" % (m.proc.pid, m.hwnd))
        rec["window_class"] = D._cls(m.hwnd)
        rec["window_title"] = D._text(m.hwnd)

        # ---- load the model, then the motion --------------------------------
        m.drop([os.path.abspath(args.model)])
        time.sleep(3.0)
        body = m.dismiss_messagebox(timeout=8)
        rec["model_load_dialog"] = body
        log("model info dialog: %r" % (body[:120] if body else None))
        time.sleep(1.0)
        m.drop([os.path.abspath(args.vmd)])
        time.sleep(3.0)
        extra = m.dismiss_messagebox(timeout=2)
        if extra:
            rec["motion_dialog"] = extra
            time.sleep(1.0)

        # ---- physics: make sure it is ON, then reset -------------------------
        rec["physics_menu_before"] = dump_menu_states(m, PHYSICS_IDS)
        checked = bool(rec["physics_menu_before"]["269"][1] & 0x8)
        # 269 物理开/关 is a checkbox MMD draws from its own state: posting its command id
        # does not change anything (measured: the trajectory is byte-for-byte the physics
        # one and the stored check flag never moves).  The mode commands 265 常开物理 /
        # 272 关闭物理 are the ones that actually switch the world.
        if args.physics == "off":
            m.command("physics_off")                 # 272
            time.sleep(2.5)
            rec["physics_menu_after_off"] = dump_menu_states(m, PHYSICS_IDS)
        else:
            if not checked:
                m.command("physics_always_on")       # 265
                time.sleep(2.5)
            if args.hard_reset:
                # the documented reset: 物理演算 off, then on again (drops the state MMD holds)
                m.command("physics_off"); time.sleep(1.5)
                rec["physics_menu_off"] = dump_menu_states(m, PHYSICS_IDS)
                m.command("physics_always_on"); time.sleep(2.5)
                rec["physics_menu_on"] = dump_menu_states(m, PHYSICS_IDS)
        if args.reset_bodies:
            m.command("physics_reset_bodies")
            time.sleep(2.0)
            rec["physics_bodies_reset"] = True
        log("physics menu: %s" % rec["physics_menu_before"])

        # ---- frame 0, then play from it and stop (the documented step) -------
        def field_length(hwnd):
            # WM_GETTEXTLENGTH carries no pointer, so unlike GetWindowText it is a
            # legitimate cross-process read of another process's control text.
            return int(D.u32.SendMessageW(hwnd, 0x000E, 0, 0))

        def goto(frame):
            e = m.by_id(554)
            if e is None:
                raise RuntimeError("frame edit (cid 554) not found")
            m.set_text(e, str(frame))
            time.sleep(0.4)
            took = field_length(e) == len(str(frame))
            rec.setdefault("goto", []).append({"frame": frame, "field_length": field_length(e)})
            if took:
                b = m.by_id(553)
                if b is not None:
                    m.click(b)
            time.sleep(0.8)
            return took

        rec["play"] = args.play
        rec["goto_frame_zero_took"] = goto(0) if not args.skip_goto else None
        if args.play:
            play = m.by_id(408)
            m.click(play); time.sleep(args.play_ms / 1000.0)
            m.click(play); time.sleep(1.5)
            rec["play_button_text_after"] = D._text(m.by_id(408))
            if args.reset_bodies_after_play:
                m.command("physics_reset_bodies")
                time.sleep(1.5)
                rec["physics_bodies_reset_after_play"] = True
            goto(0)
            rec["frame_edit_after_play"] = D._text(m.by_id(554))

        # ---- export the AVI (the only window in which MMDBridge calls the script)
        # MMD asks twice: a save-as dialog for the output name, then 'AVI导出设定'
        # for size / fps / frame range.  The settings dialog is filled with **real**
        # mouse and keyboard input: a sent WM_SETTEXT does reach MMD's edit controls
        # (WM_GETTEXTLENGTH goes 0 -> 1) but MMD then dies with 0xC0000094, integer
        # divide by zero, the moment the dialog is ok'd.
        rec["export_steps"] = []

        def wait_dialog(substr, timeout):
            t0 = time.time()
            while time.time() - t0 < timeout:
                d = m.dialog(title_substr=substr, timeout=0.4)
                if d is not None and D.u32.IsWindowVisible(d):
                    return d
                time.sleep(0.3)
            return None

        m.command("export_avi")
        d = wait_dialog("导出AVI", args.export_timeout)
        # Real input starts here: the file dialog and the AVI settings dialog are
        # driven with the mouse and the keyboard, so the desktop has to be ours.
        lock = D.DesktopLock()
        locked = lock.acquire(log)
        rec["desktop_lock"] = {"acquired": locked, "waits": lock.waits, "stolen": lock.stolen}
        if not locked:
            rec["export_steps"].append("desktop lock busy: aborted before any real input")
            log("ABORTED: desktop lock busy")
            return rec
        rec["save_dialog_seen"] = d is not None
        if d is not None:
            rec["save_dialog"] = m.dialog_snapshot(d)
            target = os.path.join(OUT_DIR_MMD, "ticket08_%s.avi" % args.case)
            btn = next((k for k in D.descendants(d)
                        if D.u32.GetDlgCtrlID(k) == 1 and D._cls(k) == "Button"), None)

            def stuck():
                return m.dialog(title_substr="导出AVI", timeout=0.2) is not None

            def clear_confirmations():
                """Answer the shell's '确认另存为' (overwrite?) box.

                MMD's own suggested name is one of the numbers already sitting in
                <MMD>/out, so the shell asks before replacing it; the confirm box is
                modal to the file dialog and nothing else can proceed until it is
                answered.
                """
                answered = 0
                for _ in range(6):
                    c = m.dialog(title_substr="确认另存为", timeout=0.3)
                    if c is None:
                        break
                    yes = None
                    for k in D.descendants(c):
                        if D._cls(k) == "Button":
                            t = D._text(k)
                            if t.startswith("是") or "是(" in t or "(&Y)" in t.upper():
                                yes = k
                    if yes is None:
                        yes = next((k for k in D.descendants(c)
                                    if D.u32.GetDlgCtrlID(k) == 6), None)
                    rec.setdefault("confirm_dialogs", []).append(
                        m.dialog_snapshot(c)["children"])
                    if yes is None:
                        m.command_to(c, 6, None)
                    else:
                        D.click_window(yes)
                    answered += 1
                    time.sleep(0.8)
                return answered

            def rect_of(hwnd):
                r = D.w.RECT()
                D.u32.GetWindowRect(hwnd, ctypes.byref(r))
                return (r.left, r.top, r.right, r.bottom)

            # The file name field is a DirectUI element: it has no usable control id
            # (the Edit with id 1001 is a hidden IME parking window and ignores
            # WM_SETTEXT), so the name is typed the way the documented manual run
            # types it -- real keystrokes into the top visible ComboBox.
            combos = sorted((rect_of(k)[1], k) for k in D.descendants(d)
                            if D._cls(k) == "ComboBox" and D.u32.IsWindowVisible(k))
            rec["save_dialog_combos"] = [rect_of(k) for _, k in combos]
            rec["save_dialog_button"] = rect_of(btn) if btn else None
            D.shot(d, os.path.join(args.out, "save_dialog.png"))
            if combos and btn is not None:
                if D.focus_window(d):
                    D.click_window(combos[0][1], pid=m.proc.pid)
                    D.select_all()
                    typed = D.type_text(target)
                    time.sleep(0.4)
                    rec["save_dialog_typed"] = typed
                    D.shot(d, os.path.join(args.out, "save_dialog_typed.png"))
                    for _ in range(6):
                        if not stuck():
                            break
                        D.click_window(btn, pid=m.proc.pid)
                        time.sleep(1.2)
                        clear_confirmations()
                else:
                    rec.setdefault("export_steps", []).append("save-as: could not take the foreground")
            for _ in range(4):
                if not stuck():
                    break
                m.command_to(d, 1, 0)          # last resort: post the ok command
                time.sleep(0.8)
            rec["save_dialog_gone"] = not stuck()
            if not rec["save_dialog_gone"]:
                D.shot(d, os.path.join(args.out, "save_dialog_stuck.png"))
            log("save-as: gone=%s" % rec["save_dialog_gone"])

        configured = False
        d = wait_dialog("AVI导出设定", 25)
        if d is not None:
            rec["avi_dialog"] = m.dialog_snapshot(d)
            controls = {D.u32.GetDlgCtrlID(k): k for k in D.descendants(d)}
            D.focus_window(d)
            wanted = ((609, str(args.start)), (610, str(args.end)), (611, "30"))
            lengths = {}
            for cid, value in wanted:
                if cid not in controls:
                    raise RuntimeError("AVI settings dialog has no control %d" % cid)
                for _ in range(4):
                    D.click_window(controls[cid], pid=m.proc.pid)
                    D.select_all()
                    D.type_digits(value)
                    time.sleep(0.35)
                    lengths[str(cid)] = field_length(controls[cid])
                    if lengths[str(cid)] == len(value):
                        break
                log("field %d = %r (text length %d)" % (cid, value, lengths[str(cid)]))
            rec["avi_fields"] = lengths
            D.shot(d, os.path.join(args.out, "avi_dialog.png"))
            ok = all(lengths.get(str(c), -1) == len(v) for c, v in wanted[:2])
            if ok:
                D.click_window(controls[1], pid=m.proc.pid)
                configured = True
                rec["export_steps"].append("ok clicked at %s" % time.strftime("%H:%M:%S"))
                log("AVI range [%s..%s] fps %s confirmed, ok clicked" % (args.start, args.end, 30))
            else:
                rec["export_steps"].append("frame range fields could not be filled")
                m.command_to(d, 2, controls.get(2))
        else:
            rec["export_steps"].append("the AVI settings dialog never appeared")
        lock.release(log)
        rec.setdefault("desktop_lock", {})["waits"] = lock.waits
        if not configured:
            rec["windows_at_failure"] = [
                m.dialog_snapshot(h) for h in D.top_windows() if D._pid(h) == m.proc.pid]
            log("FAILED: windows = %s" % [(s["cls"], s["title"]) for s in rec["windows_at_failure"]])
            return rec

        # ---- wait for the collector to finish and its messagebox -------------
        deadline = time.time() + args.timeout
        finished = None
        while time.time() < deadline:
            time.sleep(1.0)
            for h in D.top_windows():
                if D._pid(h) == m.proc.pid and D._cls(h) == "#32770" and D._text(h) != "AVI导出设定":
                    snap = m.dialog_snapshot(h)
                    txt = " ".join(t for _, c, t, v in snap["children"] if v and c in ("Static", "Button"))
                    if "oracle" in txt or "采集" in txt:
                        finished = txt
                        m.dismiss_messagebox(timeout=2)
                        break
            if finished:
                break
            if not m.alive():
                break
        rec["collector_message"] = finished
        log("collector message: %r" % (finished[:200] if finished else None))
        # give MMD a moment, then make sure no other modal is up
        time.sleep(2.0)
        for _ in range(4):
            b = m.dismiss_messagebox(timeout=1.0)
            if not b:
                break
            rec.setdefault("stray_dialogs", []).append(b)

        new_avi = new_avi_files(before_avi)
        rec["new_avi_files"] = new_avi
        time.sleep(1.0)
        for name in new_avi:
            dst = os.path.join(args.out, "mmd_" + name)
            try:
                shutil.copyfile(os.path.join(OUT_DIR_MMD, name), dst)
                os.remove(os.path.join(OUT_DIR_MMD, name))
                rec.setdefault("avi_copied", []).append(dst)
            except Exception as exc:                       # pragma: no cover
                rec.setdefault("avi_copy_errors", []).append(str(exc))
        rec["oracle_rows"] = sum(1 for _ in open(os.path.join(args.out, "oracle.jsonl"))) \
            if os.path.exists(os.path.join(args.out, "oracle.jsonl")) else 0
        m.close()
        rec["mmd_exit_code"] = m.proc.returncode
    finally:
        try:
            D.DesktopLock().release()      # never leave the desktop locked behind us
        except Exception:
            pass
        try:
            subprocess.run(["taskkill", "/F", "/IM", MMD_NAME], capture_output=True)
        except Exception:
            pass
        install.restore()
    rec["finished"] = datetime.datetime.now().isoformat(timespec="seconds")
    return rec


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--vmd", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--physics", choices=["on", "off"], default="on")
    ap.add_argument("--hard-reset", action="store_true",
                    help="the documented reset: 物理演算 off then on again")
    ap.add_argument("--reset-bodies", action="store_true", help="also send 复位刚体 before the export")
    ap.add_argument("--skip-goto", action="store_true", help="do not drive the frame box at all")
    ap.add_argument("--play", action="store_true", help="play from frame 0 and stop before exporting")
    ap.add_argument("--play-ms", type=float, default=1500.0)
    ap.add_argument("--reset-bodies-after-play", action="store_true")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=30)
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--export-timeout", type=float, default=45.0)
    ap.add_argument("--note", default="")
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)

    logfile = os.path.join(args.out, "run.log")
    os.makedirs(args.out, exist_ok=True)
    fh = open(logfile, "a", encoding="utf-8")

    def log(msg):
        line = "[%s] %s" % (datetime.datetime.now().strftime("%H:%M:%S"), msg)
        print(line, flush=True)
        fh.write(line + "\n")
        fh.flush()

    log("=== case %s vmd=%s model=%s physics=%s ===" % (args.case, args.vmd, args.model, args.physics))
    rec = run_case(args, log)
    blob = json.dumps(rec, ensure_ascii=False, indent=2)
    open(args.json or os.path.join(args.out, "run.json"), "w", encoding="utf-8").write(blob + "\n")
    log("run.json: rows=%s new_avi=%s" % (rec.get("oracle_rows"), rec.get("new_avi_files")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
