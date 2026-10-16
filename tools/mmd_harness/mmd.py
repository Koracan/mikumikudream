# -*- coding: utf-8 -*-
"""MikuMikuDance 进程驱动：启动、找窗、菜单命令、拖放载入、对话框、帧号框。

窗口与输入的底层在 win32.py；AVI 导出的步骤与还原记账在 runner.py。

MMD 专属的 id 与序列住在这里（通用 Windows 陷阱住 docs/agents/windows-pitfalls.md）

MENU 这张表是从**活着的菜单栏**上读出来的（CHS 版 v9.32 x64 + MMDBridge 1.2.4；
用 tools/mmd_harness/__main__.py 的 menu 子命令可以随时重读一遍）。三条容易踩的：

  * **205 = 工程文件（.pmm）打开**，不是「载入模型」。拿它去开 .pmx 会被 MMD 以
    「このファイルはPolygon Movie Maker用ファイルではありません」拒掉（另一个 ticket 实测）。
    载入 .pmx / .vmd 走 WM_DROPFILES（drop()），那是主窗口的 WS_EX_ACCEPTFILES 正门。
  * **269「物理开/关」发 WM_COMMAND 没有效果**。菜单状态位不动，轨迹与物理打开逐位同类
    （票 08 实测）。真正切世界的是 265（常开）与 272（关闭）。
  * MMD 是**单实例**的：进程可能把请求转交给已经存在的窗口。所以窗口是按「类名 + pid」找的，
    而且必须是我们自己那个 pid 的窗口（launch() 里就是这么判的）。

帧号框（cid 554）用 WM_SETTEXT 填是**可以**的（主窗口上的控件）。MMD 自己的对话框不行：
  见 win32.bound_set_text() 的注释与 docs/agents/windows-pitfalls.md。
"""
import os
import subprocess
import time

from . import win32 as W

MMD_CLASS = "Polygon Movie Maker"
CLASS_DIALOG = "#32770"

#: 菜单命令 id（见模块开头的说明）。字符串别名只是好读，值就是 MMD 的 id。
MENU = {
    "quit": 200,
    "new": 204,
    "open_project": 205,          # 工程文件 .pmm —— 不是载入模型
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
    "physics_toggle": 269,        # 发它没有效果（实测）
    "physics_follow_bone": 270,
    "physics_on_play": 271,
    "physics_off": 272,
    "physics_select_affected_bones": 273,
    "physics_select_all_physics_frames": 274,
    "physics_frame_toggle": 275,
    "physics_ground_body": 285,
}

#: 主窗口上的控件 id。
FRAME_EDIT = 554      # 帧号输入框
FRAME_GO = 553        # 它右边的「跳到」按钮
PLAY_BUTTON = 408     # 播放 / 停止
#: MMD 自己的 AVI 导出设定对话框里的三个框。
AVI_START = 609
AVI_END = 610
AVI_FPS = 611

#: 物理菜单里那几个 radio / check 的命令 id（状态位读法见 menu_state()）。
PHYSICS_IDS = [269, 265, 270, 272, 271]

#: shell 的「ファイルを開く」对话框里那个文件名 Edit。1001 那个是隐藏的输入法停放窗口，
#: 对它 WM_SETTEXT 没有任何效果（实测）。
SAVE_EDIT = 1148
IME_PARKING_EDIT = 1001


class MmdError(RuntimeError):
    """MMD 没按预期走。错误里必须点名「拿到的实际值」，不许只写「失败了」。"""


class MMD(object):
    """一个 MikuMikuDance 进程。一次 run 一个进程，绝不复用（物理状态不跨 case 继承）。"""

    def __init__(self, exe, log=print, wait=90.0):
        self.exe = os.path.abspath(exe)
        self.dir = os.path.dirname(self.exe)
        self.log = log
        self.wait = wait
        self.proc = None
        self.hwnd = None

    # ---- 生命周期 ---------------------------------------------------------
    def other_windows(self):
        """桌面上**别的** MMD 窗口（另一个 agent 的安装）。只用来报告，绝不碰它们。"""
        return [h for h in W.top_windows(cls=MMD_CLASS, visible_only=False)
                if W.pid_of(h) != (self.proc.pid if self.proc else None)]

    def refresh_hwnd(self, force=False):
        """重新按「类名 + pid」找主窗口。

        句柄不是永久的 ：实测过同一种坏法 —— 抓到窗口、它应了一声 WM_NULL，
        几百毫秒后那个句柄就 IsWindow()==False（MMD 在启动期会重建主窗口 / 把进程交出去）。
        所以每次投递之前都重新确认一遍，而不是拿着缓存句柄一路用到底。
        """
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
        """等主窗口真的能收消息。

        窗口句柄存在 ≠ 它能收消息 ：刚建出来的「Polygon Movie Maker」窗口在几百毫秒里
        PostMessage 会失败（返回 0 且 last-error 没有信息）。判据是 SendMessageTimeout(WM_NULL)
        有回应。
        """
        t0 = time.time()
        while time.time() - t0 < timeout:
            self.refresh_hwnd(force=True)
            if self.hwnd and W.u32.IsWindow(self.hwnd) and W.responsive(self.hwnd, 2000):
                time.sleep(settle)
                # settle 之后**再确认一次**：窗口可能刚刚被重建，缓存的句柄已经死了。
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
        """起进程并在**只属于它的窗口**上找到主窗口。

        args 是给 MMD 的命令行。不要把模型放上去 ：另一个 ticket 实测「命令行给模型」
        会让模型载入但主窗口永远不可见、后续 WM_COMMAND 也没有反应（本票没有重测，
        README 的「未验证」一节记着）。载入模型请用 drop()。
        """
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
        """先礼貌地 WM_CLOSE，收不掉再走 kill()（句柄，不是号；见下）。"""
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
        """只收**我们自己启动的那个进程**，而且只按**句柄**收（`Popen.kill()`）。

        这里不许出现一个号：号不是身份。`taskkill /PID <号>` 是按号找回来再动手 —— 那一台在我们
        看到它活着之后、这一枪落到内核之前走掉的话，号会被收回去发给别人，于是收掉的是**别人刚起
        的**那个健康进程；`taskkill /IM` 按映像名更会连带杀掉另一个 agent 的 MMD。`Popen` 手里那份
        句柄指名的是我们自己起的那一个**进程对象**（`CreateProcess` 的返回），与号后来被回收给谁
        无关 —— 它也是这条路上唯一说得出口的凭据。
        """
        if self.proc is None or self.proc.poll() is not None:
            return
        self.proc.kill()

    # ---- 菜单 -------------------------------------------------------------
    def command(self, id_or_name):
        """PostMessage(WM_COMMAND, id)。菜单命令一律**投递**，不发：MMD 的处理器可能阻塞。"""
        cid = MENU[id_or_name] if isinstance(id_or_name, str) else int(id_or_name)
        if not W.post(self.hwnd, W.WM_COMMAND, cid, 0):
            raise MmdError("posting WM_COMMAND %d failed (is the window still there?)" % cid)
        return cid

    def command_to(self, dlg, cid, ctl=None):
        """给对话框投一条 BN_CLICKED 命令（ctl 是控件句柄，可为 0）。"""
        return W.post(dlg, W.WM_COMMAND, int(cid) | (W.BN_CLICKED << 16), ctl or 0)

    def menu_lines(self):
        return W.dump_menu(self.hwnd)

    def menu_state(self, id_or_name):
        """(文本, 状态位)。checked = state & MFS_CHECKED。"""
        cid = MENU[id_or_name] if isinstance(id_or_name, str) else int(id_or_name)
        return W.menu_item(self.hwnd, cid)

    def physics_states(self, ids=None):
        out = {}
        for cid in (ids or PHYSICS_IDS):
            txt, state = self.menu_state(cid)
            out[str(cid)] = {"text": txt, "state": state,
                             "checked": bool((state or 0) & W.MFS_CHECKED)}
        return out

    # ---- 载入文件 ---------------------------------------------------------
    def drop(self, paths):
        """真拖放：把 .pmx / .vmd 交给主窗口（见 win32.send_dropfiles）。

        每一步之前都重新确认窗口（refresh_hwnd），失败就退避重试 —— 启动期的窗口会换。
        """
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
        """205 只认 .pmm 工程文件。

        拿它去开 .pmx/.vmd 会被 MMD 以「このファイルはPolygon Movie Maker用ファイルでは
        ありません」拒掉（另一个 ticket 实测），而且弹出来的框会挡住后面的每一步。
        这里先判一次扩展名，把那条弯路堵在本地。载入模型/动作走 drop()。
        """
        if not str(path).lower().endswith(".pmm"):
            raise MmdError("205 opens a project file (.pmm), it does not load a model: %r."
                           "for a model or a motion use drop() (WM_DROPFILES)" % path)
        return self.command("open_project")

    def dialogs(self, timeout=0.0, title_contains=None, cls=CLASS_DIALOG, visible_only=True):
        """我们自己进程的可见顶层对话框（不含主窗口）。"""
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
        """给控件投一次 BM_CLICK（不移动真实光标）。"""
        return W.post(hwnd, W.BM_CLICK, 0, 0)

    def dismiss_messagebox(self, timeout=3.0, exclude_titles=()):
        """点掉一个模态消息框，返回它的正文（读不到就 None）。

        没有消息框时返回 None。正文从可见的 Static / Button 子控件拼出来。
        """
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
        """把当前所有模态框点掉，返回每次的正文。载入模型后 MMD 会弹「モデル情報」等。"""
        seen = []
        for _ in range(rounds):
            body = self.dismiss_messagebox(timeout=1.0, exclude_titles=exclude_titles)
            if not body:
                break
            seen.append(body)
            time.sleep(0.6)
        return seen

    # ---- 帧号框 -----------------------------------------------------------
    def field_length(self, hwnd):
        """WM_GETTEXTLENGTH：**打进去了没有**的判据（GetWindowText 读不到别的进程）。"""
        return W.control_text_length(hwnd)

    def goto_frame(self, frame, settle=0.8):
        """填帧号框（cdid 554）再点「跳到」（553）。返回 (是否写进去了, 字段长度)。"""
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

    # ---- 播放 -------------------------------------------------------------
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
