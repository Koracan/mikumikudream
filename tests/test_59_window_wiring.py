#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 01（.scratch/gui-wiring/issues/01-session-in-the-window.md）：
**窗口持有的会话 + 菜单真的接到命令上**。

问题（spec 的 Problem Statement）：便携包没问题，可是**默认窗口是个空壳** —— src/gui/shell.cpp 自
票 13/14/15 之后没再改过，整个 src/gui/** 里只有一处 connect()（退出），菜单项是 addAction(文本)
出来的**死项**：点「新建工程」什么都不发生。本票把会话搬进窗口（gui/app_session.h）并给菜单接线，
判据是 --window-probe：**真的** QAction::trigger() 每一个菜单项，然后数命令日志长了几行。

缝（plan §7 / test-disciplines）：**子进程**跑 build/mmdm_gui.exe，只断言退出码与 stdout/stderr ——
不显示窗口、不看像素、不比对截图（offscreen 也拿不到 RHI；"画面"的通货是**要上传的那批字节**的
sha256，与 --gizmo-dump / --viewport-dump 同一条口径）。

本文件钉六件事：
  ① 动作清单的**双向**契约：探针报出来的动作集合 == 本文件自己写的那份名单（多一条/少一条都红），
     每一项的 menu / command / ticket 与那份名单一致，且**显示文本里没有「（票 N）」**这种化石；
  ② 每个菜单项触发一次**恰好产生一行**命令日志（14 项全触发一遍；撤销/重做的正控用
     $MMDM_TIMELINE_SHRINK_LAST_FRAME=1 造出一次装载期编辑 ⇒ 栈非空）；
  ③ 票 01 立的「没实现的项不是死项」这条规矩：ok=false + 点名「这一票还没做（票 0X）」；
     （★ 票 05 ★：「导出烘焙 VMD」也变成真的了 ⇒ 这一轮之后**一项都没有**"还没做"的了；
       本文件只改了那一格 ticket + 下面那个"14 项全触发"的正控多喂一个答案。它的判据在
       tests/test_63_export_baked_vmd.py。）
     （★ 票 03 ★：「打关键帧」从"点名拒绝"变成真的了 ⇒ 它的 ticket 从 3 变成 0；本文件只改了
      那一格 + 给它的触发插了一条 select:0（它要有一根选中的骨）。它自己的判据在
      tests/test_61_outliner_and_properties.py。）
     （★ 票 02 ★ 把「导入 PMX · VMD / 打开工程 / 保存工程」变成真的了：它们的 ticket 从 2 变成 0，
      本文件只动了动作清单里那三个数 + 下面那个"14 项全触发"的正控要喂 $MMDM_FILE_DIALOG_ANSWERS；
      那三项自己的判据在 tests/test_60_file_actions.py。）
  ④ 会话状态（有没有模型/动作、当前帧、活末帧、装载记录、撤销 depth/cursor、选中骨）+ 视口那一份
     与结论里那一份**同一批字节**（upload == viewport，逐字相同）；
  ⑤ 真资产（.dsh/tda/miku.pmx + .dsh/lamb/lamb-long.vmd，require_miku/require_lamb：**缺了红**，
     不 skip）：装载、擦洗、画面跟着帧变；
  ⑥ 失败路径：不存在的模型 / 不存在的动作 / 没模型就 frame:10 / 越界帧 / 空栈 undo / 未知 op 文本 /
     对话框答案队列空 / 没注入就点对话框 ⇒ **点名 + rc 非零 + 不留下半个产物**。

反证（**手工**做一次、原始输出记在票面 Comments；本文件不藏临时开关 —— 开关会让正控失去意义，
与 tests/test_13_gui_shell.py 同一条纪律）：
  A 注掉 shell.cpp 里「新建工程」那一处 connect ⇒ 重新 build ⇒ ① 红且**点名** mmdm_action_new_project
    （那个动作触发之后命令日志长了 **0 行**）；
  B 把「新建工程」接到一个**空 lambda** ⇒ 同样红（判的是"接上了"，不是"这个对象存在"）；
  A 与 B 走**同一个**判据函数（main.cpp 的 check_window_op() 的"恰好一行"规则）。

跳过与红的分界（与票 13/14/15 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在（干净克隆 / 没装 Qt）⇒ **skip**（理由里给全部候选
    路径与取回命令 —— 定位实现是 tests/test_13_gui_shell.py 的 gui_environment()）；
  * **显式指定**了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 需要完整人物模型 / 真实动作的用例走 require_miku() / require_lamb()：**缺了 ⇒ 红**
    （tests/ground_truth.py 的 RequiredAssetMissing；两条取回入口与密码来源都在那条消息里），
    **绝不 skip**。
"""
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 定位（exe / <Qt>/bin / skip-vs-红 的判据）**只有一份**：票 13 的实现。这里只借它定位。
from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402

# 会话夹具（随仓库走；缺了是 repo 坏了 ⇒ 红）。
FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_BONES = 4
FIXTURE_END = 40

# ---- 动作清单（**本文件自己写的那一份**：判据不许从实现里抄，与 test_13 的 KEY_WIDGET_NAMES 同理）----
# 稳定名 -> (挂哪个菜单, 接到哪条命令, 那一票还没做是几号；0 = 本票已实现)
ACTIONS = {
    "mmdm_action_new_project": ("mmdm_menu_file", "new_project", 0),
    # ★ 票 02 ★：这三项从"点名拒绝（这一票还没做（票 02））"变成真的文件动作 ⇒ ticket 2 -> 0。
    # 本文件**只改了这一格**（其余 11 项一字未动；新增的判据在 tests/test_60_file_actions.py）。
    "mmdm_action_import_pmx_vmd": ("mmdm_menu_file", "open_model", 0),
    "mmdm_action_open_project": ("mmdm_menu_file", "open_project", 0),
    "mmdm_action_save_project": ("mmdm_menu_file", "save_project", 0),
    # ★ 票 05 ★：「导出烘焙 VMD」从"点名拒绝（这一票还没做（票 05））"变成真的 ⇒ ticket 5 -> 0。
    # 本文件**只改了这一格**（其余 13 项一字未动；这一项自己的判据在 tests/test_63_export_baked_vmd.py）。
    "mmdm_action_export_baked_vmd": ("mmdm_menu_file", "export_baked_vmd", 0),
    "mmdm_action_quit": ("mmdm_menu_file", "quit", 0),
    "mmdm_action_undo": ("mmdm_menu_edit", "undo", 0),
    "mmdm_action_redo": ("mmdm_menu_edit", "redo", 0),
    # ★ 票 03 ★：「打关键帧」从"点名拒绝（这一票还没做（票 03））"变成真的 ⇒ ticket 3 -> 0。
    # 本文件**只改了这一格**（其余 13 项一字未动；这一项自己的判据在 tests/test_61_outliner_and_properties.py）。
    "mmdm_action_keypose": ("mmdm_menu_edit", "keypose", 0),
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_viewport", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_timeline", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panels", 0),
    # ★ 票 09 ★：**新增**的一项（动作清单只增不减）——
    #   View → 物理预览：切**会话的** profile（"stable" = 真的推进物理 / "none" = 纯 FK/IK）。
    #   本文件从票 05 交出来之后只动了这一格（新增一行）与 run_probe 的 profile 参数；
    #   它自己的判据在 tests/test_65_physics_in_the_window.py（理由写在票 09 的票面 Comments）。
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    # ★ 票 10 ★：**新增**的一项（动作清单只增不减）——
    #   View → 对齐会话相机：把视口的相机回到**会话相机**（鼠标导航用编辑器相机，这一项是回路）。
    #   本文件从票 09 交出来之后只动了这一格（新增一行）；它自己的判据在
    #   tests/test_66_viewport_navigation.py（理由写在票 10 的票面 Comments）。
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "align_camera", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}
# 没实现的那几项：触发时必须**恰好**给出这句（票面要求"探针对这些项要求恰好这种结论"）。
NOT_IMPLEMENTED = [name for name, spec in ACTIONS.items() if spec[2] != 0]

# 三个注入（本文件显式清掉再按用例设置；默认全部不生效）。
INJECTIONS = ("MMDM_FILE_DIALOG_ANSWERS", "MMDM_TIMELINE_SHRINK_LAST_FRAME",
              "MMDM_TIMELINE_CACHE_CORRUPT", "MMDM_TIMELINE_TIME_BASE",
              "MMDM_TIMELINE_WRITE_EDIT", "MMDM_EDIT_BYPASS")

# ★ 票 02 ★：本文件有一个用例要**真的**驱动那三个文件动作（"每条 trigger 恰好一行"的正控），
# 它需要一个可写的临时目录（产物**不写进仓库**：build/ 已被 gitignore 覆盖）。
TMP = os.path.join(ROOT, "build", "test-tmp", "t59-window-wiring")

SHA256 = re.compile(r"^[0-9a-f]{64}$")
HEX64 = r"[0-9a-f]{64}"

# [STEP] 行（schema 固定：谁把字段删了/改名了，这些正则先红）。
STEP = re.compile(
    r"^\[STEP\] window op (?P<index>\d+) (?P<op>\S+) ok=(?P<ok>[01]) status=(?P<status>\S+) "
    r"action=(?P<action>\S+) command=(?P<command>\S+) log_delta=(?P<log_delta>-?\d+) "
    r"log_lines=(?P<log_lines>\d+) upload=(?P<upload>\S+) viewport=(?P<viewport>\S+) "
    r"upload_vertices=(?P<upload_vertices>\d+) upload_indices=(?P<upload_indices>\d+) "
    r"upload_frame=(?P<upload_frame>\d+) state=(?P<state>.*?) "
    r"upload_error=(?P<upload_error>.*?) message=(?P<message>.*)$")
ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
PANEL_LINE = re.compile(r"^\[PANEL\] window properties objectName=(?P<name>\S+) found=(?P<found>[01]) "
                        r"text=(?P<text>.*)$")
STATE_FIELD = re.compile(r"(?P<key>[a-z_]+)=(?P<value>'[^']*'|\S+)")
ACTION_COUNT = re.compile(r"^\[OK\] gui window probe: actions=(?P<actions>\d+) ops=(?P<ops>\d+) "
                          r"log_lines=(?P<log_lines>\d+)", re.MULTILINE)


# ---------------------------------------------------------------- 子进程入口
def run_probe(*ops, **kwargs):
    """跑一次 --window-probe：**自己把 <Qt>/bin 前置到 PATH**（否则被系统另一份 Qt 遮蔽 ⇒ 假红），
    显式清掉注入环境变量再按用例设置，强制 offscreen。

    ★ 票 09 ★：profile= 是**这次会话**的物理 profile（默认 "none"）。为什么默认 none：票 01–05 立的
    判据（接线 / 文件动作 / 大纲面板 / 视口时间轴 / 导出）判的都不是"跑不跑物理"，那些用例在票 09 之前
    跑的就是 profile=none 的会话；默认给 none 让它们一个字都不用改（现场与代价也不变）。
    "窗口**默认**跑物理"这条判据在 tests/test_65_physics_in_the_window.py —— 那里传 profile=None
    （**不给** --profile，走产品默认）。
    """
    timeout = kwargs.pop("timeout", 900)
    extra = kwargs.pop("env", None) or {}
    profile = kwargs.pop("profile", "none")
    if kwargs:
        raise TypeError("run_probe 收到多余的关键字参数：%r" % (kwargs,))
    argv = ["--window-probe"]
    if profile is not None:
        argv += ["--profile", profile]
    for op in ops:
        argv += ["--window-op", op]
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    for name, value in extra.items():
        env[name] = value
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def run_raw(*argv, **kwargs):
    """跑一次 mmdm_gui（原样的命令行；用来验模式级拒绝：--help / 互斥 / 未知参数）。"""
    timeout = kwargs.pop("timeout", 300)
    if kwargs:
        raise TypeError("run_raw 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    for name in INJECTIONS:
        env.pop(name, None)
    return subprocess.run([environment.exe, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env, cwd=ROOT)


def text_of(proc):
    return proc.stdout + proc.stderr


def steps(proc):
    """所有 [STEP] 行（原样 + 解析后的字段）。"""
    out = []
    for line in proc.stdout.splitlines():
        match = STEP.match(line.strip())
        if match:
            fields = match.groupdict()
            fields["raw"] = line.strip()
            fields["state_fields"] = parse_state(fields["state"])
            out.append(fields)
    return out


def parse_state(text):
    return {m.group("key"): m.group("value").strip("'") for m in STATE_FIELD.finditer(text)}


def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


def panel_text(proc):
    for line in proc.stdout.splitlines():
        match = PANEL_LINE.match(line.strip())
        if match:
            return match.groupdict()
    return None


def one_step(proc, index):
    for step in steps(proc):
        if int(step["index"]) == index:
            return step
    raise AssertionError("探针没有打出第 %d 条 op 的 [STEP] 行：\n%s" % (index, text_of(proc)))


def repo_relative(path):
    """交给 exe 的路径尽量是**仓库相对**的（日志里不许出现绝对盘符 —— cmd 重定向会吞掉它；
    这条纪律写在票面与 app_session.h 里）。跨盘符（relpath 抛 ValueError）时原样用绝对路径。"""
    try:
        return os.path.relpath(path, ROOT)
    except ValueError:
        return path


# ---------------------------------------------------------------- ① 动作清单（双向）
class ActionListContractTest(unittest.TestCase):
    """探针报出来的动作集合 == 本文件自己写的那一份（多一条/少一条都红）+ 台账一致 + 没有化石标签。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("trigger:mmdm_action_new_project")
        cls.blob = text_of(cls.proc)

    def test_probe_is_green_on_a_single_trigger(self):
        self.assertEqual(self.proc.returncode, 0, "单条 trigger 必须绿（rc=0）：\n%s" % self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_action_set_is_the_same_on_both_sides(self):
        """清单型判据**双向**判（test-disciplines §3.2）：白名单 ⊆ 候选 + 候选 ⊆ 白名单。"""
        found = set(action_lines(self.proc))
        expected = set(ACTIONS)
        self.assertEqual(expected - found, set(),
                         "这些动作在窗口里**不存在**（动作清单与窗口漂了）：%s\n%s"
                         % (sorted(expected - found), self.blob))
        self.assertEqual(found - expected, set(),
                         "窗口里多出这些动作（本文件的名单要跟上，多出来的每一条都要写理由）：%s\n%s"
                         % (sorted(found - expected), self.blob))

    def test_every_action_has_the_menu_command_and_ticket_from_the_list(self):
        for name, fields in action_lines(self.proc).items():
            menu, command, ticket = ACTIONS[name]
            self.assertEqual(fields["objectName"], name,
                             "%s 的 objectName 与稳定名不一致（中文文本不许当键）：%s" % (name, fields))
            self.assertEqual(fields["menu"], menu, "%s 挂错菜单了：%s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s 接错命令了：%s" % (name, fields))
            self.assertEqual(int(fields["ticket"]), ticket, "%s 的票号台账不对：%s" % (name, fields))

    def test_no_display_label_keeps_the_fossil_ticket_suffix(self):
        """票面：菜单标签里的「（票 N）」占位**删掉**（它是占位时代的化石）。"""
        for name, fields in action_lines(self.proc).items():
            self.assertNotIn("（票", fields["label"],
                             "%s 的显示文本里还留着「（票 N）」化石：%r" % (name, fields["label"]))
            self.assertTrue(fields["label"].strip(), "%s 的显示文本是空的" % name)

    def test_the_properties_panel_no_longer_says_it_is_a_placeholder(self):
        """票面：「属性占位（票 18 起接编辑控件）」那句也删掉 —— 判的是**活控件**的 text()。"""
        panel = panel_text(self.proc)
        self.assertIsNotNone(panel, "探针没打出 [PANEL] 行（属性面板那一格）：\n%s" % self.blob)
        self.assertEqual(panel["name"], "mmdm_properties_state")
        self.assertEqual(panel["found"], "1", "属性面板里找不到那一格：\n%s" % self.blob)
        self.assertNotIn("属性占位", panel["text"], "属性面板还是占位文本：%r" % panel["text"])
        self.assertNotIn("（票", panel["text"], "属性面板里还留着「（票 N）」化石：%r" % panel["text"])

    def test_the_menu_titles_and_the_key_widget_contract_are_untouched(self):
        """票 13 的键位契约（13/13 + 四个菜单）本票**一个字都没动**。"""
        self.assertIn("key widgets=13/13", self.proc.stdout, self.blob)
        self.assertIn("menus=File,Edit,View,Help", self.proc.stdout, self.blob)


# ---------------------------------------------------------------- ② 每个菜单项恰好一行命令日志
class EveryTriggerProducesExactlyOneLogLineTest(unittest.TestCase):
    """14 项全触发一遍：每一项**恰好**产生一行命令日志（没接上 ⇒ 0 行 ⇒ 红）。

    撤销/重做的正控：$MMDM_TIMELINE_SHRINK_LAST_FRAME=1 在**装载期**做一次真实编辑（走唯一写回缝），
    于是栈非空（depth>=1）⇒ 撤销/重做这两项是"会成功"的那条路；其余项按各自的处境（新建工程=ok、
    没实现的那几项=点名拒绝）走。
    """

    @classmethod
    def setUpClass(cls):
        # 菜单顺序：撤销/重做要放在「新建工程」**之前**（新建工程会把会话清空 ⇒ 那时栈就空了）。
        triggers = ["undo", "redo"] + [name.split("mmdm_action_")[1] for name in ACTIONS
                                       if name not in ("mmdm_action_undo", "mmdm_action_redo")]
        cls.ops = [("trigger:mmdm_action_" + name) for name in triggers]
        # ★ 票 03 ★：「打关键帧」现在是**真的**了 ⇒ 它要有一根选中的骨（没有选中骨 ⇒ 点名拒绝，
        # 那是它自己的失败路径，不是这一条正控要的东西）。所以它的触发前面插一条 select:0
        # —— 与票 02 给那三项喂路径答案同一个道理：正控要给这一项它需要的现场。
        cls.ops.insert(cls.ops.index("trigger:mmdm_action_keypose"), "select:0")
        # ★ 票 02 ★：那三个文件动作从"点名拒绝"变成真的了 ⇒ 它们要**路径**。无头下路径来自票 01 立的
        # $MMDM_FILE_DIALOG_ANSWERS（唯一入口 FileDialogAnswers），队列**按触发顺序**取，所以这里的
        # 三个答案必须与 cls.ops 里那三项的顺序一致（导入 PMX · VMD / 打开工程 / 保存工程）：
        #   ① 夹具 .pmx（导入 = 新会话 + 装上模型）
        #   ② 下面先自己存出来的一份工程文件（打开工程走既有的工程文件实现）
        #   ③ 一个可写的产物路径（保存工程）
        #   ④ 一个可写的产物路径（★ 票 05 ★ 导出烘焙 VMD —— 它现在是**真的**了，要一个目标路径）
        os.makedirs(TMP, exist_ok=True)
        cls.project = os.path.join(TMP, "trigger-all.project.json")
        seed = run_raw("--timeline-dump", os.path.join(TMP, "trigger-all-seed.json"),
                       "--model", FIXTURE_MODEL, "--motion", FIXTURE_MOTION, "--profile", "none",
                       "--timeline-scrub", "0", "--project-save", cls.project)
        if seed.returncode != 0:
            raise AssertionError("造不出「打开工程」那一项要用的工程文件：\n%s" % text_of(seed))
        cls.saved = os.path.join(TMP, "trigger-all-saved.project.json")
        # ★ 票 05 ★：导出那一项也要一个路径（它的产物；答案队列**按触发顺序**取，所以它在最后）。
        cls.baked = os.path.join(TMP, "trigger-all-baked.vmd")
        answers = ";".join([FIXTURE_MODEL, cls.project, cls.saved, cls.baked])
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, *cls.ops,
                             env={"MMDM_TIMELINE_SHRINK_LAST_FRAME": "1",
                                  "MMDM_FILE_DIALOG_ANSWERS": answers})
        cls.blob = text_of(cls.proc)

    def test_all_fourteen_triggers_are_green_and_each_grows_the_log_by_exactly_one(self):
        self.assertEqual(self.proc.returncode, 0,
                         "14 个菜单项全触发一遍必须绿（rc=0）：\n%s" % self.blob)
        listed = steps(self.proc)
        triggered = [step for step in listed if step["op"].startswith("trigger:")]
        self.assertEqual(len(triggered), len(ACTIONS),
                         "触发过的菜单项条数不对：%d（期望 %d）\n%s"
                         % (len(triggered), len(ACTIONS), self.blob))
        for step in triggered:
            self.assertEqual(step["log_delta"], "1",
                             "%s 触发之后命令日志长了 %s 行（期望**恰好 1 行**）—— 这一项没接上会话"
                             "（判据与反证 A/B 共用同一个 check_window_op()）：\n%s"
                             % (step["op"], step["log_delta"], step))

    def test_every_triggered_action_reports_its_own_stable_name(self):
        for step in steps(self.proc):
            if not step["op"].startswith("trigger:"):
                continue
            self.assertEqual(step["action"], step["op"].split(":", 1)[1],
                             "触发之后那条结论属于别的动作（说明这个 QAction 没接上）：%s" % step)

    def test_there_is_no_unimplemented_item_left(self):
        """★ 票 05 ★：票 01 立的「没实现的项不是死项」这条规矩这一轮**用完了** —— 14 项全是真的。

        这一条仍然会失败（不是空转）：本文件那份名单里一旦出现"这一票还没做"的项，或者探针报出来的
        任何一项**自己**说 status=not-implemented（有人把某一项退回"点名拒绝"），当场红。
        """
        self.assertEqual(NOT_IMPLEMENTED, [],
                         "票 05 之后不该还有「这一票还没做」的项（本文件的台账与实现漂了？）")
        for step in steps(self.proc):
            if not step["op"].startswith("trigger:"):
                continue
            self.assertNotEqual(step["status"], "not-implemented",
                                "%s 还是「这一票还没做」（票 01 的规矩这一轮该用完了）：%s"
                                % (step["op"], step["raw"]))

    def test_undo_and_redo_really_walk_the_cursor_over_the_load_time_edit(self):
        """$MMDM_TIMELINE_SHRINK_LAST_FRAME=1 造出的那一次装载期编辑：撤销/重做各走一步（游标动、depth 不动）。"""
        opened = one_step(self.proc, 1)
        self.assertEqual(opened["state_fields"]["undo_depth"], "1", opened["raw"])
        self.assertEqual(opened["state_fields"]["undo_cursor"], "1", opened["raw"])
        undone = one_step(self.proc, 2)
        self.assertEqual((undone["ok"], undone["status"]), ("1", "ok"), undone["raw"])
        self.assertEqual(undone["state_fields"]["undo_cursor"], "0", undone["raw"])
        self.assertEqual(undone["state_fields"]["undo_depth"], "1", undone["raw"])
        self.assertIn("shrink-last-frame-keys", undone["message"], undone["raw"])
        redone = one_step(self.proc, 3)
        self.assertEqual((redone["ok"], redone["status"]), ("1", "ok"), redone["raw"])
        self.assertEqual(redone["state_fields"]["undo_cursor"], "1", redone["raw"])

    def test_the_summary_counts_every_action_and_every_op(self):
        match = ACTION_COUNT.search(self.proc.stdout)
        self.assertIsNotNone(match, self.blob)
        self.assertEqual(int(match.group("actions")), len(ACTIONS), self.blob)
        self.assertEqual(int(match.group("ops")), len(self.ops) + 2, self.blob)
        self.assertEqual(int(match.group("log_lines")), len(self.ops) + 2, self.blob)


# ---------------------------------------------------------------- ③ 会话状态 + 画面那一批字节
class SessionStateAndUploadBytesTest(unittest.TestCase):
    """装载 / 擦洗 / 选中：会话状态可判，且"要上传的那批字节"跟着帧走（画面跟着动）。"""

    @classmethod
    def setUpClass(cls):
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "frame:0", "frame:5", "select:3")
        cls.blob = text_of(cls.proc)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_open_model_reports_the_session_without_a_motion(self):
        step = one_step(self.proc, 0)
        state = step["state_fields"]
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(state["has_session"], "1", step["raw"])
        self.assertEqual(state["has_model"], "1", step["raw"])
        self.assertEqual(state["has_motion"], "0", step["raw"])
        self.assertEqual(state["model"], FIXTURE_MODEL_NAME, step["raw"])
        self.assertEqual(state["bones"], str(FIXTURE_BONES), step["raw"])
        self.assertEqual(state["frame"], "0", step["raw"])
        self.assertIn(FIXTURE_MODEL, step["message"], step["raw"])

    def test_open_motion_sets_the_live_end_and_the_load_record(self):
        step = one_step(self.proc, 1)
        state = step["state_fields"]
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(state["has_motion"], "1", step["raw"])
        self.assertEqual(state["end"], str(FIXTURE_END), step["raw"])
        self.assertEqual(state["load_end"], str(FIXTURE_END), step["raw"])

    def test_scrubbing_moves_the_frame_and_the_bytes(self):
        first = one_step(self.proc, 2)      # frame:0
        second = one_step(self.proc, 3)     # frame:5
        self.assertEqual(first["state_fields"]["frame"], "0", first["raw"])
        self.assertEqual(second["state_fields"]["frame"], "5", second["raw"])
        for step in (first, second):
            self.assertRegex(step["upload"], SHA256, "指纹必须是 sha256：%s" % step["raw"])
            self.assertEqual(int(step["upload_frame"]), int(step["state_fields"]["frame"]),
                             "上传的那批字节必须属于会话当前那一帧：%s" % step["raw"])
        self.assertNotEqual(first["upload"], second["upload"],
                            "第 0 帧与第 5 帧的字节**必须**不同（画面跟着帧动）：\n%s\n%s"
                            % (first["raw"], second["raw"]))

    def test_the_viewport_holds_exactly_the_bytes_the_conclusion_reports(self):
        """控件与探针读**同一份**结论：视口里那一份指纹 == 结论里那一份（逐字相同）。"""
        checked = 0
        for step in steps(self.proc):
            if step["upload"] == "-":
                continue
            checked += 1
            self.assertEqual(step["viewport"], step["upload"],
                             "控件里那份要上传的字节与结论里那份不是同一批：%s" % step["raw"])
        self.assertGreaterEqual(checked, 4, "没有任何一条 op 报出要上传的字节：\n%s" % self.blob)

    def test_select_bone_names_the_index_and_the_bone(self):
        step = one_step(self.proc, 4)
        state = step["state_fields"]
        self.assertEqual((step["ok"], step["status"]), ("1", "ok"), step["raw"])
        self.assertEqual(state["selected_bone"], "3", step["raw"])
        self.assertNotEqual(state["selected_name"], "", step["raw"])
        self.assertIn(state["selected_name"], step["message"], step["raw"])

    def test_the_real_character_and_the_real_motion_move_the_picture(self):
        """真资产（require_miku / require_lamb：**缺了红**，不 skip）：206 根骨、两帧的字节不同。"""
        model = repo_relative(gt.require_miku())
        motion = repo_relative(gt.require_lamb())
        proc = run_probe("open-model:" + model, "open-motion:" + motion, "frame:0", "frame:10")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        opened = one_step(proc, 1)
        state = opened["state_fields"]
        self.assertEqual(state["has_model"], "1", opened["raw"])
        self.assertEqual(state["has_motion"], "1", opened["raw"])
        self.assertEqual(state["bones"], "206", "TDA ミク 的骨数：%s" % opened["raw"])
        self.assertGreater(int(state["end"]), 0, opened["raw"])
        frame0 = one_step(proc, 2)
        frame10 = one_step(proc, 3)
        self.assertGreater(int(frame10["upload_vertices"]), 20000, frame10["raw"])
        self.assertEqual(frame10["viewport"], frame10["upload"], frame10["raw"])
        self.assertNotEqual(frame0["upload"], frame10["upload"],
                            "真模型 + 真动作上，第 0 帧与第 10 帧的字节必须不同：\n%s\n%s"
                            % (frame0["raw"], frame10["raw"]))


# ---------------------------------------------------------------- ④ 失败路径（点名 + rc 非零 + 不留半个产物）
class FailurePathsTest(unittest.TestCase):
    """每一条都要：**点名** + rc 非零 + 不留下半个产物（与 test-disciplines §1 的成对交付）。"""

    def test_a_model_that_does_not_exist_is_named_and_leaves_the_previous_session_alone(self):
        missing = "assets/fixtures/no-such-model-anywhere.pmx"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "select:3", "open-model:" + missing)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "打不开的模型必须 rc 非零：\n%s" % blob)
        self.assertIn(missing, blob, "报错必须点名那个路径：\n%s" % blob)
        # 不留下半个产物：会话仍然是**上一条**那个会话（模型还在、选择还在、帧没动）。
        last = steps(proc)[-1]
        self.assertEqual(last["ok"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["has_model"], "1", last["raw"])
        self.assertEqual(last["state_fields"]["model"], FIXTURE_MODEL_NAME, last["raw"])
        self.assertEqual(last["state_fields"]["selected_bone"], "3", last["raw"])

    def test_a_motion_that_does_not_exist_is_named_and_leaves_the_previous_session_alone(self):
        missing = "assets/fixtures/no-such-motion-anywhere.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "open-motion:" + missing)
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn(missing, blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["state_fields"]["has_motion"], "1",
                         "上一条会话（带动作的那一个）必须原样留着：%s" % last["raw"])
        self.assertEqual(last["state_fields"]["end"], str(FIXTURE_END), last["raw"])

    def test_a_frame_without_a_model_is_refused_by_name(self):
        proc = run_probe("frame:10")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "没有模型就 frame:10 必须 rc 非零：\n%s" % blob)
        self.assertIn("frame:10", blob, blob)
        self.assertIn("还没有会话", blob, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0", blob)

    def test_an_out_of_range_frame_is_refused_and_the_cursor_does_not_move(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "frame:%d" % (FIXTURE_END + 1))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("第 %d 帧不在" % (FIXTURE_END + 1), blob, blob)
        self.assertIn("越界的擦洗不许静默夹取", blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["ok"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["frame"], "0", "越界的擦洗把游标动了：%s" % last["raw"])

    def test_undo_on_an_empty_stack_is_refused_by_name(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "undo")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("没有可撤销的一步", blob, blob)
        last = steps(proc)[-1]
        self.assertEqual(last["state_fields"]["undo_depth"], "0", last["raw"])
        self.assertEqual(last["state_fields"]["undo_cursor"], "0", last["raw"])

    def test_selecting_a_bone_that_does_not_exist_is_refused_by_name(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "select:%d" % (FIXTURE_BONES + 5))
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("只有 %d 根骨" % FIXTURE_BONES, blob, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["selected_bone"], "-1", blob)

    def test_an_unknown_op_is_refused_by_name_at_parse_time(self):
        proc = run_raw("--window-probe", "--window-op", "bogus-op:text")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, "未知 op 文本 = 解析期拒绝（rc=2）：\n%s" % blob)
        self.assertIn("bogus-op:text", blob, blob)
        self.assertIn("认不出来", blob, blob)
        self.assertIn("trigger:<动作稳定名>", blob, "报错里要给出语法：\n%s" % blob)

    def test_an_unknown_action_name_is_refused_by_name(self):
        proc = run_raw("--window-probe", "--window-op", "trigger:mmdm_action_no_such_action")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("mmdm_action_no_such_action", blob, blob)
        self.assertIn("mmdm_action_new_project", blob, "报错里要列出清单：\n%s" % blob)

    def test_the_window_mode_is_mutually_exclusive_with_the_other_modes(self):
        proc = run_raw("--window-probe", "--window-op", "trigger:mmdm_action_new_project", "--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 1, blob)
        self.assertIn("--smoke-test", blob, blob)
        self.assertIn("不能与 --window-probe 同时用", blob, blob)

    def test_the_window_probe_needs_at_least_one_op(self):
        proc = run_raw("--window-probe")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("一个 --window-op 都没给", blob, blob)


# ---------------------------------------------------------------- ⑤ 文件对话框注入（本票立的规矩）
class FileDialogInjectionTest(unittest.TestCase):
    """$MMDM_FILE_DIALOG_ANSWERS 的规矩：注入时按顺序取；**队列空 ⇒ 点名拒绝**（不许静默当成取消）。"""

    def test_an_injected_answer_drives_the_file_action_and_prints_one_info_line(self):
        proc = run_probe("open-model:", "open-motion:", "frame:0",
                         env={"MMDM_FILE_DIALOG_ANSWERS": FIXTURE_MODEL + ";" + FIXTURE_MOTION})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("[INFO] 文件对话框注入：", blob, blob)
        self.assertIn("第 1/2 个答案", blob, blob)
        self.assertIn("第 2/2 个答案", blob, blob)
        self.assertEqual(one_step(proc, 0)["state_fields"]["model"], FIXTURE_MODEL_NAME, blob)
        self.assertEqual(one_step(proc, 1)["state_fields"]["has_motion"], "1", blob)
        # 注入那一行**不进**命令日志（否则「每条 trigger 恰好一行」这条判据会被它污染）。
        for step in steps(proc):
            self.assertEqual(step["log_delta"], "1", step["raw"])

    def test_an_empty_answer_queue_is_a_named_refusal(self):
        proc = run_probe("open-model:", env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, "队列空必须是**拒绝**（rc 非零）：\n%s" % blob)
        self.assertIn("答案队列**空了**", blob, blob)
        self.assertIn("不许静默当成「用户取消了」", blob, blob)
        self.assertEqual(steps(proc)[-1]["state_fields"]["has_session"], "0", blob)

    def test_without_an_injection_the_dialog_is_a_named_refusal(self):
        proc = run_probe("open-model:")
        blob = text_of(proc)
        self.assertNotEqual(proc.returncode, 0, blob)
        self.assertIn("$MMDM_FILE_DIALOG_ANSWERS", blob,
                      "没注入时要**点名**那条注入通道（无头下 QFileDialog 会永远等下去）：\n%s" % blob)
        self.assertIn("没有", blob, blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
