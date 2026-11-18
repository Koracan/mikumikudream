# -*- coding: utf-8 -*-
"""MikuMikuDance 进程驱动：启动、找窗、菜单、拖放载入、对话框、帧号框。

菜单 id 从活着的菜单栏读出；载入 .pmx / .vmd 走拖放，205 只认 .pmm 工程文件。
命令 269 发出去没有效果，切换物理用 265（常开）和 272（关闭）。
MMD 是单实例的，窗口按类名加进程 id 找，只认自己启动的那个进程。
帧号框（554）可以用 WM_SETTEXT 填，MMD 自己的对话框不行。
"""
import os
import subprocess
import time

from . import win32 as W

MMD_CLASS = "Polygon Movie Maker"
CLASS_DIALOG = "#32770"

#: 键是可读别名，值是 MMD 的菜单 id。
MENU = {
    "quit": 200,
    "new": 204,
    "open_project": 205,
    "import_pose": 202,
    "export_pose": 203,
    "save": 207,
    "save_as": 208,
    "import_motion": 209,
    "export_motion": 210,
    "export_avi": 223,            # 「渲染到 AVI 文件」：MMDBridge 只在这期间调脚本
    "export_image": 276,
    "physics_show_bodies": 264,
    "physics_always_on": 265,
    "physics_gravity": 266,
    "physics_about": 267,
    "physics_reset_bodies": 268,
    "physics_toggle": 269,
    "physics_follow_bone": 270,
    "physics_on_play": 271,
    "physics_off": 272,
    "physics_select_affected_bones": 273,
    "physics_select_all_physics_frames": 274,
    "physics_frame_toggle": 275,
    "physics_ground_body": 285,
}

FRAME_EDIT = 554      # 帧号输入框
FRAME_GO = 553        # 它右边的「跳到」按钮
PLAY_BUTTON = 408     # 播放 / 停止
#: MMD 自己的 AVI 导出设定对话框里的三个框。
AVI_START = 609
AVI_END = 610
AVI_FPS = 611

PHYSICS_IDS = [269, 265, 270, 272, 271]

SAVE_EDIT = 1148
IME_PARKING_EDIT = 1001


class MmdError(RuntimeError):
    """错误里必须点名实际拿到的值，不能只说失败。"""


class MMD(object):
    """一次 run 一个进程，绝不复用：物理状态不跨 case 继承。"""

    def __init__(self, exe, log=print, wait=90.0):
        self.exe = os.path.abspath(exe)
        self.dir = os.path.dirname(self.exe)
        self.log = log
        self.wait = wait
        self.proc = None
        self.hwnd = None

    def other_windows(self):
        """桌面上别的 MMD 窗口；只用来报告，绝不碰它们。"""
        return [h for h in W.top_windows(cls=MMD_CLASS, visible_only=False)
                if W.pid_of(h) != (self.proc.pid if self.proc else None)]

    def refresh_hwnd(self, force=False):
        """每次投递前重新找主窗口：MMD 启动期会重建窗口，缓存的句柄会失效。"""
        if not self.proc:
            return self.hwnd
        mine = W.top_windows(cls=MMD_CLASS, pid=self.proc.pid, visible_only=False)
        if not mine:
            return None if force else self.hwnd
        if force or self.hwnd is None or not W.u32.IsWindow(self.hwnd):
            for h in mine:
                if W.responsive(h, 1000):
                    self.hwnd = h
                    break
            else:
                self.hwnd = mine[0]
        return self.hwnd

    def wait_ready(self, timeout=60.0, settle=2.0):
        """句柄存在不等于能收消息；用 WM_NULL 有回应当判据。"""
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.refresh_hwnd(force=True)
            if self.hwnd and W.u32.IsWindow(self.hwnd) and W.responsive(self.hwnd, 2000):
                time.sleep(settle)

                self.refresh_hwnd(force=True)
                if (self.hwnd and W.u32.IsWindow(self.hwnd)
                        and W.class_name(self.hwnd) == MMD_CLASS):
                    return True
            if self.proc.poll() is not None:
                raise MmdError("MMD exited while we waited for it to become ready (rc=%s); the other MMD windows on the desktop: %r"
                               % (self.proc.returncode, [W.text(h) for h in self.other_windows()]))
            time.sleep(0.5)
        raise MmdError("waited %ss and the main window %s still does not answer WM_NULL (IsWindow=%s)"
                       % (timeout, self.hwnd,
                          bool(self.hwnd and W.u32.IsWindow(self.hwnd))))

    def launch(self, args=(), timeout=None, settle=2.0):
        """起进程并找属于它的主窗口；模型不能放命令行上，要用 drop() 载入。"""
        timeout = self.wait if timeout is None else timeout
        self.proc = subprocess.Popen([self.exe, *[str(a) for a in args]], cwd=self.dir)
        t0 = time.time()
        while time.time() - t0 < timeout:
            mine = W.top_windows(cls=MMD_CLASS, pid=self.proc.pid, visible_only=False)
            if mine:
                self.hwnd = mine[0]
                self.wait_ready(timeout=timeout, settle=settle)
                return self
            if self.proc.poll() is not None:
                others = [W.text(h) for h in W.top_windows(cls=MMD_CLASS) if W.pid_of(h) != self.proc.pid]
                raise MmdError(
                    "MMD exited during startup (rc=%s): %s. Note that MMD is single-instance, "
                    "so if a process of the same exe is already running, the new process hands the request over and exits by itself; "
                    "the other MMD windows on the desktop right now: %r" % (self.proc.returncode, self.exe, others))
            time.sleep(0.5)
        raise MmdError("no %r window belonging to pid=%s showed up within %ss of the launch"
                       % (timeout, self.proc.pid, MMD_CLASS))

    def alive(self):
        return (self.proc is not None and self.proc.poll() is None
                and self.hwnd is not None and bool(W.u32.IsWindow(self.hwnd)))

    def close(self, kill_after=20.0):
        if self.proc is None or self.proc.poll() is not None:
            return
        if self.hwnd:
            W.post(self.hwnd, W.WM_CLOSE, 0, 0)
        t0 = time.time()
        while time.time() - t0 < kill_after:
            if self.proc.poll() is not None:
                return
            time.sleep(0.25)
        self.kill()

    def kill(self):
        """只收自己启动的进程，按句柄不按 pid：pid 会被回收，按映像名会误杀别的 agent 的 MMD。"""
        if self.proc is None or self.proc.poll() is not None:
            return
        self.proc.kill()

    def command(self, id_or_name):
        """菜单命令一律投递，因为 MMD 的处理器可能阻塞。"""
        cid = MENU[id_or_name] if isinstance(id_or_name, str) else int(id_or_name)
        if not W.post(self.hwnd, W.WM_COMMAND, cid, 0):
            raise MmdError("posting WM_COMMAND %d failed (is the window still there?)" % cid)
        return cid

    def command_to(self, dlg, cid, ctl=None):
        """给对话框投 BN_CLICKED 命令，ctl 是控件句柄，可为 0。"""
        return W.post(dlg, W.WM_COMMAND, int(cid) | (W.BN_CLICKED << 16), ctl or 0)

    def menu_lines(self):
        return W.dump_menu(self.hwnd)

    def menu_state(self, id_or_name):
        """返回 (文本, 状态位)，checked 由 MFS_CHECKED 判定。"""
        cid = MENU[id_or_name] if isinstance(id_or_name, str) else int(id_or_name)
        return W.menu_item(self.hwnd, cid)

    def physics_states(self, ids=None):
        out = {}
        for cid in (ids or PHYSICS_IDS):
            txt, state = self.menu_state(cid)
            out[str(cid)] = {"text": txt, "state": state,
                             "checked": bool((state or 0) & W.MFS_CHECKED)}
        return out

    def drop(self, paths):
        """把 .pmx / .vmd 拖给主窗口；每次都重新确认窗口，启动期窗口会换。"""
        last = None
        for attempt in range(6):
            self.refresh_hwnd(force=True)
            if self.hwnd and W.u32.IsWindow(self.hwnd) and W.responsive(self.hwnd, 2000):
                try:
                    return W.send_dropfiles(self.hwnd, paths, attempts=1)
                except RuntimeError as exc:
                    last = str(exc)
            else:
                last = "the window is not there or does not answer (hwnd=%s IsWindow=%s)" % (
                    self.hwnd, bool(self.hwnd and W.u32.IsWindow(self.hwnd)))
            if self.proc.poll() is not None:
                raise MmdError("MMD exited before we posted the drop (rc=%s); the other MMD windows on the desktop: %r"
                               % (self.proc.returncode,
                                  [W.text(h) for h in self.other_windows()]))
            time.sleep(1.0)
        raise MmdError("WM_DROPFILES did not get into %r after 6 attempts: %s" % (paths, last))

    def open_project(self, path):
        if not str(path).lower().endswith(".pmm"):
            raise MmdError("205 opens a project file (.pmm), it does not load a model: %r."
                           "for a model or a motion use drop() (WM_DROPFILES)" % path)
        return self.command("open_project")

    def dialogs(self, timeout=0.0, title_contains=None, cls=CLASS_DIALOG, visible_only=True):
        """自己进程的可见顶层对话框，不含主窗口。"""
        def scan():
            out = []
            for h in W.top_windows(cls=cls, pid=self.proc.pid, visible_only=visible_only):
                if h == self.hwnd:
                    continue
                if title_contains is not None and title_contains not in W.text(h):
                    continue
                out.append(h)
            return out

        if timeout <= 0:
            return scan()
        t0 = time.time()
        while True:
            got = scan()
            if got:
                return got
            if time.time() - t0 > timeout:
                return []
            time.sleep(0.2)

    def dialog_snapshot(self, hwnd):
        return {"hwnd": int(hwnd), "cls": W.class_name(hwnd), "title": W.text(hwnd),
                "children": [[W.ctrl_id(k), W.class_name(k), W.text(k), W.visible(k)]
                             for k in W.descendants(hwnd)],
                "rect": W.rect(hwnd)}

    def by_id(self, cid, root=None):
        for k in W.descendants(root or self.hwnd):
            if W.ctrl_id(k) == cid and W.visible(k):
                return k
        return None

    def click(self, hwnd):
        """给控件投一次 BM_CLICK，不移动真实光标。"""
        return W.post(hwnd, W.BM_CLICK, 0, 0)

    def dismiss_messagebox(self, timeout=3.0, exclude_titles=()):
        """点掉一个模态框；返回从可见 Static / Button 子控件拼出的正文，没有则 None。"""
        candidates = [h for h in self.dialogs(timeout=timeout)
                      if W.text(h) not in exclude_titles]
        if not candidates:
            return None
        d = candidates[0]
        body = "\n".join(t for _, c, t, v in self.dialog_snapshot(d)["children"]
                         if v and c in ("Static", "Button") and t)
        buttons = [k for k in W.descendants(d)
                   if W.class_name(k) == "Button" and W.visible(k)]
        if buttons:
            # 默认按钮（id 1 = OK/是）优先，其次是最左边那个。
            buttons.sort(key=lambda b: (W.ctrl_id(b) != 1, W.ctrl_id(b)))
            W.post(d, W.WM_COMMAND, W.ctrl_id(buttons[0]) | (W.BN_CLICKED << 16), buttons[0])
            time.sleep(0.3)
            if W.u32.IsWindow(d) and W.visible(d):
                W.post(buttons[0], W.BM_CLICK, 0, 0)
        return body

    def dismiss_all_messageboxes(self, rounds=6, exclude_titles=()):
        """点掉当前所有模态框，返回每次的正文。"""
        seen = []
        for _ in range(rounds):
            body = self.dismiss_messagebox(timeout=1.0, exclude_titles=exclude_titles)
            if not body:
                break
            seen.append(body)
            time.sleep(0.6)
        return seen

    def field_length(self, hwnd):
        """用 WM_GETTEXTLENGTH 判断字是否写进去了（GetWindowText 读不到别的进程）。"""
        return W.control_text_length(hwnd)

    def goto_frame(self, frame, settle=0.8):
        """填帧号框并点跳到，返回 (是否写进去, 字段长度)。"""
        edit = self.by_id(FRAME_EDIT)
        if edit is None:
            raise MmdError("the main window has no frame number box (cid %d)" % FRAME_EDIT)
        W.bound_set_text(edit, str(frame))
        time.sleep(0.4)
        took = self.field_length(edit) == len(str(frame))
        if took:
            go = self.by_id(FRAME_GO)
            if go is not None:
                self.click(go)
        time.sleep(settle)
        return took, self.field_length(edit)

    def play(self, seconds, settle=1.5):
        button = self.by_id(PLAY_BUTTON)
        if button is None:
            raise MmdError("the main window has no play button (cid %d)" % PLAY_BUTTON)
        self.click(button)
        time.sleep(seconds)
        self.click(button)
        time.sleep(settle)
        return W.text(button)

    def screenshot(self, hwnd, path):
        try:
            return W.screenshot_bmp(hwnd, path)
        except Exception as exc:                     # 图只是给人看的，失败不该毁掉一次 run
            self.log("the screenshot failed (%s): %s" % (path, exc))
            return None
