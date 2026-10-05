# -*- coding: utf-8 -*-
"""一个 case 从头跑到尾，并把全过程写进 run.json。

一次调用 = **一个全新的 MMD 进程**（物理状态不跨 case 继承）。步骤（每一步都记进 run.json）：

  1. 解析安装（显式路径，见 install.resolve）
  2. 把采集器 scripts/mmd_oracle_collect.py + tools/hashing.py + 配置装进安装；改写插件 ini（UTF-16）
  3. 起 MMD（不带命令行参数），找**属于这个 pid** 的主窗口
  4. 拖放载入模型 -> 点掉「モデル情報」-> 拖放载入动作 -> 点掉它的框
  5. 物理：on = 265（常开）/ off = 272；--hard-reset 走「272 再 265」；--reset-bodies 走 268
  6. 帧号框设到 start 帧（可先播一段再回来）
  7. 文件 -> 导出AVI（223）：保存框与「AVI导出设定」**用真鼠标键盘**填（见下）
  8. 等采集器收工（oracle.jsonl + provenance.json），把 AVI 从安装里搬出来
  9. **逐字节还原安装**（Deployment.restore），拿 hash_table() 当证据
 10. 读回 oracle.jsonl（oracle.Oracle），把点名的骨的轨迹摘要写进 run.json

★ 为什么两个对话框必须用真输入 ★

  Win32.bound_set_text()（WM_SETTEXT）**确实**能写进 MMD 自己的对话框（WM_GETTEXTLENGTH 0 -> 1），
  但按「确定」的那一刻 MMD 立刻以 0xC0000094（整数除零）死掉（票 08 实测）。
  所以这一段是唯一的真键鼠区间：动手之前先拿桌面锁，点之前先 WindowFromPoint 确认像素属于本进程，
  点完立刻放锁。见 docs/agents/windows-pitfalls.md 与 desktop_lock.DesktopLock。

★ 不能做的两件事（都不是「小心一点」就能避免的）★

  * 不要用 taskkill /F /IM MikuMikuDance*.exe 收尾：同一个映像名下可能有另一个 agent 的 MMD。
    这里只按**我们自己的 pid** 收尾（mmd.MMD.kill）。
  * 不要把模型放到命令行上：另一个 ticket 实测那样会让模型载入但主窗口永远不可见、
    WM_COMMAND 没有反应（本票没有重测；README 的「未验证」一节记着）。
"""
import datetime
import json
import os
import platform
import sys
import time
import traceback

from . import desktop_lock as DL
from . import install as I
from . import mmd as M
from . import oracle as O
from . import win32 as W

HARNESS_VERSION = "1"

SAVE_DIALOG_TITLE = "导出AVI"          # shell 的保存框（标题里带这个）
AVI_SETTINGS_TITLE = "AVI导出设定"     # MMD 自己的导出设定框
OVERWRITE_TITLE = "确认另存为"         # shell 的「要不要覆盖」框

#: 采集器收工时那个框里会出现这些词之一（采集器自己写的文案）。
COLLECTOR_HINTS = ("oracle", "采集")


class CaseAborted(RuntimeError):
    """没做成任何真输入就退出了（例如桌面锁拿不到）——**不是**采到了坏数据。"""


class CaseSpec(object):
    """一次 case 的全部入参。"""

    def __init__(self, case, model, motion, out_dir, install=None, physics="on",
                 start=0, end=30, fps=30, hard_reset=False, reset_bodies=False,
                 play=False, play_seconds=1.5, export_timeout=45.0, collector_timeout=420.0,
                 lock_timeout=900.0, bone=None, operator="mmd_harness", note="",
                 repo=I.REPO_ROOT, screenshots=True):
        self.case = case
        self.model = os.path.abspath(model)
        self.motion = os.path.abspath(motion)
        self.out_dir = os.path.abspath(out_dir)
        self.install = install
        self.physics = physics
        self.start = int(start)
        self.end = int(end)
        self.fps = int(fps)
        self.hard_reset = bool(hard_reset)
        self.reset_bodies = bool(reset_bodies)
        self.play = bool(play)
        self.play_seconds = float(play_seconds)
        self.export_timeout = float(export_timeout)
        self.collector_timeout = float(collector_timeout)
        self.lock_timeout = float(lock_timeout)
        self.bone = bone
        self.operator = operator
        self.note = note
        self.repo = os.path.abspath(repo)
        self.screenshots = bool(screenshots)

    def as_dict(self):
        return dict(self.__dict__)


def make_log(logfile):
    """日志同时进 stdout 与 <out>/run.log（人看的现场）。"""
    handle = open(logfile, "a", encoding="utf-8")

    def log(message):
        line = "[%s] %s" % (datetime.datetime.now().strftime("%H:%M:%S"), message)
        print(line, flush=True)
        handle.write(line + "\n")
        handle.flush()

    log.handle = handle
    return log


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def _sha(path):
    try:
        return I.sha256_file(path)
    except OSError:
        return None


def install_out(mmd):
    return os.path.join(os.path.dirname(mmd.exe), "out")


# ------------------------------------------------------------------ 装 / 载入
def deploy(spec, install, log, rec):
    """把采集器、hashing.py、配置装进去，并改写插件 ini。返回 Deployment（调用方负责还原）。"""
    dep = I.Deployment(install, log)
    collector_src = os.path.join(spec.repo, "scripts", I.COLLECTOR_FILENAME)
    hashing_src = os.path.join(spec.repo, "tools", I.HASHING_FILENAME)
    for path in (collector_src, hashing_src):
        if not os.path.isfile(path):
            raise I.DeployError("the repository has no %s: the collector has to be deployed from the copy in the repository (no editing on the spot)" % path)

    deployed_collector = dep.replace_file(os.path.join(install.scripts, I.COLLECTOR_FILENAME),
                                          collector_src)
    deployed_hashing = dep.replace_file(os.path.join(install.scripts, I.HASHING_FILENAME),
                                        hashing_src)
    config = I.collector_config(
        spec.out_dir, spec.case, spec.model, spec.motion,
        switches={"physics_enabled": spec.physics == "on", "morph_weights": 0,
                  "ik_tracks": "untouched"},
        operator=spec.operator,
        note=(spec.note + "\nautomation: tools/mmd_harness (case=%s)" % spec.case),
        physics_reset=True)
    dep.replace(os.path.join(install.scripts, I.CONFIG_FILENAME), I.config_bytes(config))

    ini_before = open(install.settings_ini, "rb").read()
    _dec, enc = I.ini_codec(ini_before)
    patched = I.patch_plugin_ini(ini_before, {
        "ScriptName": I.COLLECTOR_FILENAME, "StartFrame": str(spec.start),
        "EndFrame": str(spec.end), "ScriptCallSetting": "1", "ExportFPS": str(spec.fps)})
    dep.replace(install.settings_ini, patched)

    source_sha = _sha(collector_src)
    deployed_sha = _sha(deployed_collector)
    rec["collector"] = {
        "source": collector_src, "source_sha256": source_sha,
        "deployed_path": deployed_collector, "deployed_sha256": deployed_sha,
        "match": source_sha == deployed_sha,
        "hashing_source_sha256": _sha(hashing_src),
        "hashing_deployed_sha256": _sha(deployed_hashing),
        "config_path": os.path.join(install.scripts, I.CONFIG_FILENAME),
        "config": config,
    }
    if not rec["collector"]["match"]:
        raise I.DeployError("the deployed copy and the repository copy disagree on sha256 (%s != %s) -- the identity of the collector is not trustworthy"
                            % (deployed_sha, source_sha))
    settings = I.read_plugin_settings(install.settings_ini)
    rec["plugin_ini"] = {"path": install.settings_ini, "codec": enc,
                         "settings": {k: settings.get(k) for k in I.PLUGIN_KEYS}}
    rec["plugin_settings"] = rec["plugin_ini"]["settings"]
    return dep


def load_inputs(mmd, spec, log, rec):
    """拖放模型 -> 点框 -> 拖放动作 -> 点框。"""
    rec["drops"] = []
    rec.setdefault("cross_process_alloc", {})
    mmd.drop([spec.model])
    time.sleep(3.0)
    # ★ 量一次「模型对话框还开着」的时候能不能往 MMD 里分配内存 ★
    # 另一个 ticket 报的是「载入模型之后 VirtualAllocEx 开始被拒」。这里不传这句话，只量：
    # 三个时刻的值都进 run.json 的 cross_process_alloc，读的人拿数说话。
    rec["cross_process_alloc"]["with_model_dialog_open"] = W.try_cross_process_alloc(mmd.proc.pid)
    body = mmd.dismiss_messagebox(timeout=12)
    rec["drops"].append({"path": spec.model, "dialog": body})
    log("model load (model info) = %r" % (body[:60] if body else None))
    time.sleep(1.0)
    mmd.drop([spec.motion])
    time.sleep(3.0)
    extra = mmd.dismiss_messagebox(timeout=3)
    rec["drops"].append({"path": spec.motion, "dialog": extra})
    if extra:
        time.sleep(1.0)
    log("motion load (frames) = %r" % (extra[:60] if extra else None))


def set_physics(mmd, spec, log, rec):
    """物理开关：off = 272；on = 265（必要时先切），--hard-reset 走「272 再 265」。"""
    before = mmd.physics_states()
    rec["physics"] = {"mode": spec.physics, "menu_before": before}
    if spec.physics == "off":
        mmd.command("physics_off")
        time.sleep(2.5)
        rec["physics"]["menu_after"] = mmd.physics_states()
    else:
        checked = bool(before.get("269", {}).get("checked"))
        if not checked:
            mmd.command("physics_always_on")
            time.sleep(2.5)
        if spec.hard_reset:
            mmd.command("physics_off")
            time.sleep(1.5)
            rec["physics"]["menu_off"] = mmd.physics_states()
            mmd.command("physics_always_on")
            time.sleep(2.5)
            rec["physics"]["menu_on"] = mmd.physics_states()
        rec["physics"]["menu_after"] = mmd.physics_states()
    if spec.reset_bodies:
        mmd.command("physics_reset_bodies")
        time.sleep(2.0)
        rec["physics"]["bodies_reset"] = True
    log("the physics menu: %s" % {k: v["checked"] for k, v in rec["physics"]["menu_after"].items()})


# ------------------------------------------------------------------ 真输入那一段
def drive_save_dialog(mmd, dialog, target, log, rec, out_dir):
    """shell 的保存框：文件名是 DirectUI 元素（带 id 1001 的 Edit 是隐藏的输入法停放窗口，
    对它 WM_SETTEXT 没有效果），只能点进上面的 ComboBox 用**真键盘**打字。"""
    rec["save_dialog"] = mmd.dialog_snapshot(dialog)
    button = next((k for k in W.descendants(dialog)
                   if W.ctrl_id(k) == 1 and W.class_name(k) == "Button"), None)
    combos = sorted((W.rect(k)[1], k) for k in W.descendants(dialog)
                    if W.class_name(k) == "ComboBox" and W.visible(k))
    rec["save_dialog_combos"] = [W.rect(k) for _, k in combos]
    rec["save_dialog_button"] = W.rect(button) if button else None
    if rec.get("screenshots", True):
        mmd.screenshot(dialog, os.path.join(out_dir, "save_dialog.bmp"))

    def stuck():
        return bool(mmd.dialogs(timeout=0.2, title_contains=SAVE_DIALOG_TITLE))

    def answer_overwrite():
        answered = 0
        for _ in range(6):
            boxes = mmd.dialogs(timeout=0.3, title_contains=OVERWRITE_TITLE)
            if not boxes:
                break
            box = boxes[0]
            yes = None
            for k in W.descendants(box):
                if W.class_name(k) != "Button":
                    continue
                label = W.text(k)
                if label.startswith("是") or "是(" in label or "(&Y)" in label.upper():
                    yes = k
            rec.setdefault("confirm_dialogs", []).append(mmd.dialog_snapshot(box)["children"])
            if yes is None:
                mmd.command_to(box, 6, None)
            else:
                W.click_window(yes, pid=mmd.proc.pid)
            answered += 1
            time.sleep(0.8)
        return answered

    typed = None
    if combos and button is not None:
        if W.focus_window(dialog):
            W.click_window(combos[0][1], pid=mmd.proc.pid)
            W.select_all()
            typed = W.type_text(target)
            time.sleep(0.4)
            if rec.get("screenshots", True):
                mmd.screenshot(dialog, os.path.join(out_dir, "save_dialog_typed.bmp"))
            for _ in range(6):
                if not stuck():
                    break
                W.click_window(button, pid=mmd.proc.pid)
                time.sleep(1.2)
                answer_overwrite()
        else:
            rec.setdefault("export_steps", []).append("save dialog: could not get the foreground window")
    rec["save_dialog_typed"] = typed
    for _ in range(4):
        if not stuck():
            break
        mmd.command_to(dialog, 1, 0)
        time.sleep(0.8)
    rec["save_dialog_gone"] = not stuck()
    if not rec["save_dialog_gone"] and rec.get("screenshots", True):
        mmd.screenshot(dialog, os.path.join(out_dir, "save_dialog_stuck.bmp"))
    log("save dialog: gone=%s (the name that was typed in = %r)" % (rec["save_dialog_gone"], typed))
    return rec["save_dialog_gone"]


def drive_avi_settings(mmd, dialog, spec, log, rec, out_dir):
    """MMD 自己的「AVI导出设定」：三个框**逐字**打进去，再用 WM_GETTEXTLENGTH 核对。

    ★ 这里的每一个字都是真键盘 ★（见模块开头：WM_SETTEXT 填这个框会让 MMD 以 0xC0000094 死掉）。
    """
    rec["avi_dialog"] = mmd.dialog_snapshot(dialog)
    controls = {W.ctrl_id(k): k for k in W.descendants(dialog)}
    W.focus_window(dialog)
    wanted = ((M.AVI_START, str(spec.start)), (M.AVI_END, str(spec.end)), (M.AVI_FPS, str(spec.fps)))
    lengths = {}
    for cid, value in wanted:
        if cid not in controls:
            raise M.MmdError("the AVI settings dialog has no control %d (the ones it has: %s)"
                             % (cid, sorted(c for c in controls if c > 0)))
        for _ in range(4):
            W.click_window(controls[cid], pid=mmd.proc.pid)
            W.select_all()
            W.type_digits(value)
            time.sleep(0.35)
            lengths[str(cid)] = mmd.field_length(controls[cid])
            if lengths[str(cid)] == len(value):
                break
        log("AVI settings dialog %d = %r (field length %d)" % (cid, value, lengths[str(cid)]))
    rec["avi_fields"] = lengths
    if rec.get("screenshots", True):
        mmd.screenshot(dialog, os.path.join(out_dir, "avi_dialog.bmp"))
    ok = all(lengths.get(str(c)) == len(v) for c, v in wanted[:2])
    if ok:
        W.click_window(controls[1], pid=mmd.proc.pid)
        rec.setdefault("export_steps", []).append("AVI settings dialog: OK has been clicked")
    else:
        rec.setdefault("export_steps", []).append("AVI settings dialog: the frame range did not go in (the lengths do not match)")
        mmd.command_to(dialog, 2, controls.get(2))
    return ok


def export_avi(mmd, spec, log, rec, lock):
    """导出：拿锁 -> 223 -> 保存框 -> AVI 设定框 -> 放锁。全程真输入都在锁里。"""
    rec["export_steps"] = []
    rec["screenshots"] = spec.screenshots
    if not lock.acquire(timeout=spec.lock_timeout):
        rec["desktop_lock"] = lock.report()
        raise CaseAborted("the desktop lock is not available (owner=%s): not a single real input was done" % (lock.holder,))
    try:
        mmd.command("export_avi")
        dialog = None
        deadline = time.time() + spec.export_timeout
        while time.time() < deadline:
            found = mmd.dialogs(timeout=0.4, title_contains=SAVE_DIALOG_TITLE)
            if found:
                dialog = found[0]
                break
            time.sleep(0.3)
        rec["save_dialog_seen"] = dialog is not None
        if dialog is None:
            rec["export_steps"].append("the save dialog did not appear (%ss)" % spec.export_timeout)
            raise M.MmdError("the save dialog of the AVI export did not appear")
        target = os.path.join(install_out(mmd), "harness_%s.avi" % spec.case)
        drive_save_dialog(mmd, dialog, target, log, rec, spec.out_dir)

        # 保存框关掉之后，shell 的「确认另存为」可能**晚一点**才冒出来（实测两种顺序都出现过）：
        # 它是模态的，不答掉下一步的「AVI导出设定」永远不会出现。等它的同时顺手答。
        settings = None
        deadline = time.time() + spec.export_timeout
        seen = []
        while time.time() < deadline:
            found = mmd.dialogs(timeout=0.4, title_contains=AVI_SETTINGS_TITLE)
            if found:
                settings = found[0]
                break
            boxes = mmd.dialogs(timeout=0, title_contains=OVERWRITE_TITLE)
            if boxes:
                for box in boxes:
                    rec.setdefault("confirm_dialogs", []).append(mmd.dialog_snapshot(box)["children"])
                    yes = next((k for k in W.descendants(box)
                                if W.class_name(k) == "Button"
                                and (W.text(k).startswith("是") or W.text(k) == "&Yes")), None)
                    if yes is None:
                        mmd.command_to(box, 6, None)
                    else:
                        W.click_window(yes, pid=mmd.proc.pid)
                    time.sleep(0.6)
            titles = tuple(W.text(h) for h in mmd.dialogs(timeout=0))
            if titles and titles not in seen:
                seen.append(titles)
                log("the dialogs on the desktop while waiting for %s: %r" % (AVI_SETTINGS_TITLE, list(titles)))
            time.sleep(0.3)
        if settings is None:
            rec["export_steps"].append("%s did not appear (waited %.0fs)" % (AVI_SETTINGS_TITLE, spec.export_timeout))
            rec["dialog_titles_while_waiting"] = [list(t) for t in seen]
            rec["windows_at_failure"] = [mmd.dialog_snapshot(h) for h in mmd.dialogs(timeout=0)]
            raise M.MmdError("%s did not appear (waited %.0fs; the dialogs on the desktop: %r)"
                             % (AVI_SETTINGS_TITLE, spec.export_timeout, seen[-1] if seen else None))
        configured = drive_avi_settings(mmd, settings, spec, log, rec, spec.out_dir)
    finally:
        lock.release(log)
        rec["desktop_lock"] = lock.report()
    if not configured:
        raise M.MmdError("the AVI settings dialog was not configured (the frame range did not go in)")
    rec.setdefault("export_steps", []).append("OK has been clicked, the export starts %s" % _now())
    return target


def wait_for_collector(mmd, spec, log, rec):
    """等采集器收工：先看那个框，其次看产物齐了、RecWindow 没了。"""
    deadline = time.time() + spec.collector_timeout
    message = None
    while time.time() < deadline:
        time.sleep(1.0)
        for h in mmd.dialogs(timeout=0):
            if AVI_SETTINGS_TITLE in W.text(h):
                continue
            snap = mmd.dialog_snapshot(h)
            body = " ".join(t for _, c, t, v in snap["children"]
                            if v and c in ("Static", "Button") and t)
            if any(hint in body for hint in COLLECTOR_HINTS):
                message = body
                mmd.dismiss_messagebox(timeout=2)
                break
        if message:
            break
        have = (os.path.isfile(os.path.join(spec.out_dir, "oracle.jsonl"))
                and os.path.isfile(os.path.join(spec.out_dir, "provenance.json")))
        rec_window = W.top_windows(cls="RecWindow", pid=mmd.proc.pid, visible_only=False)
        if have and not rec_window and time.time() - (deadline - spec.collector_timeout) > 5:
            break
        if not mmd.alive():
            break
    rec["collector_message"] = message
    log("the collector closing dialog = %r" % (message[:120] if message else None))
    time.sleep(2.0)
    rec["stray_dialogs"] = mmd.dismiss_all_messageboxes(rounds=4,
                                                       exclude_titles=(AVI_SETTINGS_TITLE,))
    return message


# ------------------------------------------------------------------ 主流程
def run_case(spec, log):
    """跑一个 case，返回 run.json 的那份 dict。**任何**退出路径上安装都被还原。"""
    rec = {"case": spec.case, "started": _now(),
           "harness": {"version": HARNESS_VERSION, "module": __file__},
           "spec": spec.as_dict()}
    os.makedirs(spec.out_dir, exist_ok=True)
    install = I.resolve(spec.install)
    rec["install_identity"] = install.identity()
    rec["install_identity"]["resolved_via"] = (
        "the explicit --install / $%s" % I.ENV_VAR) if (spec.install or os.environ.get(I.ENV_VAR)) else (
        "the candidate table install.SEARCH (the one that hit is in root)")
    bad = install.deploy_problems()
    if bad:
        raise I.DeployError("the collector cannot be deployed to this install right now:\n  - " + "\n  - ".join(bad))
    rec["environment"] = {
        "python": sys.version.replace("\n", " "),
        "executable": sys.executable,
        "platform": platform.platform(),
        "cwd": os.getcwd(),
        "repo": spec.repo,
        "dpi": W.dpi_report(),
    }
    rec["inputs"] = {"model": {"path": spec.model, "sha256": _sha(spec.model)},
                     "motion": {"path": spec.motion, "sha256": _sha(spec.motion)}}
    lock = DL.DesktopLock(log=log)
    dep = None
    mmd = None
    aborted = None
    try:
        dep = deploy(spec, install, log, rec)
        mmd = M.MMD(install.exe, log=log)
        mmd.launch()
        rec["mmd"] = {"exe": mmd.exe, "pid": mmd.proc.pid, "hwnd": int(mmd.hwnd),
                      "window_class": W.class_name(mmd.hwnd), "window_title": W.text(mmd.hwnd)}
        log("MMD came up pid=%d hwnd=%s" % (mmd.proc.pid, mmd.hwnd))
        rec["cross_process_alloc"] = {"after_launch": W.try_cross_process_alloc(mmd.proc.pid)}
        load_inputs(mmd, spec, log, rec)
        rec["cross_process_alloc"]["after_model_dialog"] = W.try_cross_process_alloc(mmd.proc.pid)
        set_physics(mmd, spec, log, rec)

        rec["frames"] = {"start": spec.start, "end": spec.end, "fps": spec.fps}
        took, length = mmd.goto_frame(spec.start)
        rec["goto_start"] = {"wrote": took, "field_length": length}
        if spec.play:
            rec["play_button_text_after"] = mmd.play(spec.play_seconds)
            mmd.goto_frame(spec.start)
        rec["frame_edit_after"] = W.text(mmd.by_id(M.FRAME_EDIT) or 0)

        out_before = set(os.listdir(install.out)) if os.path.isdir(install.out) else set()
        try:
            export_avi(mmd, spec, log, rec, lock)
        except CaseAborted as exc:
            aborted = str(exc)
            rec["aborted"] = aborted
            log("aborted: %s" % aborted)
        else:
            wait_for_collector(mmd, spec, log, rec)
            # ★ 只搬**这次运行新出现**的文件 ★
            # 早先的版本拿 listdir(out) 当「新文件」，把安装里原有的 31 个 AVI 一起搬走了 ——
            # 那是数据损坏，不是交接。判据只能是「开工时清单里没有它」。
            after = set(os.listdir(install.out)) if os.path.isdir(install.out) else set()
            new_names = sorted(n for n in after - out_before
                               if os.path.isfile(os.path.join(install.out, n)))
            rec["avi"] = {"out_listing_before": sorted(out_before),
                          "out_listing_after": sorted(after),
                          "new_files": new_names, "copied": [], "copy_errors": []}
            for name in new_names:
                src = os.path.join(install.out, name)
                dst = os.path.join(spec.out_dir, "mmd_" + name)
                try:
                    I.copy_out(src, dst)
                    os.remove(src)
                    rec["avi"]["copied"].append(dst)
                except OSError as exc:               # pragma: no cover
                    rec["avi"]["copy_errors"].append("%s: %s" % (name, exc))
            # ★ 这一次运行到底碰了安装里的哪些文件 ★
            # 「渲染到 AVI 文件」写哪儿由 MMD 自己的保存框决定（输入法全角会把路径换成
            # C：、Users、… 那种，落到 <MMD>/bak/<子目录>/ 下），所以必须当场记下来，
            # 而不是假设它在 out/。
            rec["install_changes_during_run"] = dep.changes()
        mmd.close()
        if mmd.proc is not None:
            rec["mmd_exit_code"] = mmd.proc.returncode
    except Exception as exc:
        # ★ 失败也要留证据 ★：run.json 是这一趟的现场记录，不是「成功才有」的装饰；
        # 没有它，下一次只能靠重跑才知道当时窗口长什么样。
        rec["error"] = "%s: %s" % (type(exc).__name__, exc)
        rec["traceback"] = traceback.format_exc()
        log("failed: %s" % rec["error"])
        if mmd is not None and mmd.proc is not None:
            try:
                rec["windows_at_failure"] = [mmd.dialog_snapshot(h) for h in mmd.dialogs(timeout=0)]
            except Exception:
                pass
    finally:
        if mmd is not None:
            mmd.kill()
        if lock.held:
            lock.release(log)
        if dep is not None:
            actions = dep.restore()
            rec["install_restore_actions"] = {"restored": len(actions["restored"]),
                                              "removed": len(actions["removed"])}
            rec["install_hashes"] = dep.hash_table()
            mismatches = dep.verify()
            rec["install_restored"] = not mismatches
            rec["install_mismatches"] = mismatches
            rec["install_unrecoverable"] = dep.unrecoverable()
            if rec["install_unrecoverable"]:
                log("* these files could not be restored (a human has to look): %r" % rec["install_unrecoverable"][:5])
            if mismatches:
                log("* the install was not restored cleanly: %r" % mismatches[:10])
            else:
                log("the install was restored byte for byte (all %d hashes identical)" % len(rec["install_hashes"]["files"]))

    # 读回：采集器把 oracle.jsonl / provenance.json 直接写进 spec.out_dir
    rec["oracle"] = {"path": os.path.join(spec.out_dir, "oracle.jsonl"),
                     "provenance_path": os.path.join(spec.out_dir, "provenance.json"),
                     "rows": 0, "bones": [], "frame_span": None}
    if os.path.isfile(rec["oracle"]["path"]):
        data = O.Oracle.load(rec["oracle"]["path"])
        first, last = data.frame_range()
        rec["oracle"].update({"rows": data.rows, "bones": data.bones(),
                              "frame_span": [first, last], "layout": data.layout,
                              "provenance_inputs": data.inputs()})
        if spec.bone:
            series_x = data.series(spec.bone, "x", (first, last))
            rec["readouts"] = {
                "bone": spec.bone,
                "trajectory": data.bone_window(spec.bone, first, last),
                "x_series": series_x,
                "y_series": data.series(spec.bone, "y", (first, last)),
                "x_all_the_same": len(set(series_x)) == 1,
                "y_at_first": data.translation(spec.bone, first)[1],
                "y_at_last": data.translation(spec.bone, last)[1],
            }
    rec["desktop_lock"] = lock.report()
    rec["finished"] = _now()
    rec["ok"] = (bool(rec.get("install_restored")) and not rec.get("install_unrecoverable")
                 and rec["oracle"]["rows"] > 0 and not aborted)
    return rec


def write_run_json(rec, out_dir):
    path = os.path.join(out_dir, "run.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(rec, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return path
