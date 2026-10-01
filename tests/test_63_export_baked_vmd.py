#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 05（.scratch/gui-wiring/issues/05-export-baked-vmd.md）：
**导出烘焙 VMD 走算子**（File → 导出烘焙 VMD）—— 产物与 CLI 那条命令**逐字节相同**。

病根：票 01 把菜单接到会话上，可是这一项**点名拒绝**（"这一票还没做（票 05）"）。本票把它接上：
`export_baked_vmd(path)` 把**这个会话**的动作经**算子入口**（run_operator("bake", …) —— 与 CLI 的
`mmdm bake` **同一条路、同一批参数语义**）塌陷成纯 FK，产物与 CLI 跑同一条算子**逐字节相同**。

本文件钉七件事：
  ① **逐字节对账**：同一模型 + 同一动作 + 同一 profile / substeps / 起始帧下，GUI 产物 sha256 ==
     CLI 那条命令产物的 sha256（两条命令都印在断言消息里）；
  ② **源 PMX / 源 VMD 一个字节都不动**（导出前后 sha256 相同），**产物只有一个文件**（没有 .part
     残留、也没有 manifest.json 落在产物目录里 —— 算子的 manifest 写在临时目录、随它删）；
  ③ **工程文件那条路**（动作内嵌）也能导出，且与"模型 + 动作"那条路在**同一次输入**下**逐字节相同**；
  ④ 失败路径（每条一个用例）：没有会话 / 没有动作 / 目标目录不存在 / 路径是目录 / 路径被占用（写盘失败）
     / 注入队列空 / 没注入就点菜单 ⇒ **点名 + rc 非零 + 不留半个产物**；
  ⑤ 契约：动作清单里**只有** mmdm_action_export_baked_vmd 的 ticket 5 → 0；--smoke-test 仍
     key widgets=13/13；--window-probe 的"每条 trigger 恰好一行"继续；
  ⑥ 真资产（.dsh/tda/miku.pmx + .dsh/lamb/lamb-long.vmd，require_miku / require_lamb：**缺了红**，
     不 skip）真的导出一次并与 CLI 产物对账；
  ⑦ 反证（**手工**做一次、原始输出记在票面 Comments；本文件不藏临时开关 —— 开关会让正控失去意义）：
     **A** 让 GUI 走"未烘焙的 FK 直出"（跳过烘焙算子，直接把会话动作的字节当产物）⇒ 与 CLI 的字节
     对账红；**B** 让写盘失败被吞掉（返回 ok=1 但不写文件）⇒「产物必须存在且字节数非零」红。
     A 与 B 走**同一个**判据函数（assert_exported_product()，下面那一个）。

★ 判据的期望值从哪来 ★：GUI 产物的期望 sha256 **不是**被测实现自己说的，而是**同一个 exe 的 CLI 那条
命令**（`mmdm.exe bake …`）写出来的另一份产物的 sha256；源文件的期望 sha256 是导出**之前**用 Python
自己算的。两条都独立于 AppSession 的实现。

跳过与红的分界（与票 13/59/60 **同一份定位实现**，不抄第二份）：
  * build/mmdm_gui.exe 或它要的 <Qt>/bin 不在 ⇒ **skip**（理由与候选路径由 test_13_gui_shell 给）；
  * 显式指定了 $MMDM_GUI_EXE / $MMDM_QT_ROOT 却指空 ⇒ **红**；
  * 需要完整人物模型 / 真实动作的用例走 require_miku() / require_lamb()：**缺了 ⇒ 红**（不 skip）。
"""
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 探针的跑法与解析**只有一份**（票 59 的实现）：本文件借它，不抄第二份。
from test_59_window_wiring import run_probe, run_raw, text_of, steps, one_step  # noqa: E402
# GUI exe / <Qt>/bin 的定位与 skip-vs-红 的判据**只有一份**（票 13 的实现）。
from test_13_gui_shell import gui_environment  # noqa: E402
import ground_truth as gt  # noqa: E402

FIXTURE_MODEL = "assets/fixtures/single-joint-pendulum.pmx"
FIXTURE_MOTION = "assets/fixtures/single-joint-pendulum.vmd"
FIXTURE_MODEL_NAME = "単関節振り子"
FIXTURE_END = 40
# 算子的产物名规则（唯一一份实现在 src/bake/bake_operator.cpp 的 file_stem + "_baked.vmd"）。
CLI_PRODUCT_NAME = "single-joint-pendulum_baked.vmd"

TMP = "build/test-tmp/t63-export-baked-vmd"     # 交给 exe 的路径一律**仓库相对**（日志纪律）
TMP_ABS = os.path.join(ROOT, TMP)

# ---- 动作清单（**本文件自己写的那一份**；与票 59/60 那两份只差这一个 ticket 5 -> 0）----
# 稳定名 -> (挂哪个菜单, 接到哪条命令, 那一票还没做是几号；0 = 已经实现)
ACTIONS = {
    "mmdm_action_new_project": ("mmdm_menu_file", "new_project", 0),
    "mmdm_action_import_pmx_vmd": ("mmdm_menu_file", "open_model", 0),
    "mmdm_action_open_project": ("mmdm_menu_file", "open_project", 0),
    "mmdm_action_save_project": ("mmdm_menu_file", "save_project", 0),
    # ★ 票 05 ★：这一格从 5 变成 0（本文件与票 59/60 那两份台账都跟着改；理由写在票面 Comments）。
    "mmdm_action_export_baked_vmd": ("mmdm_menu_file", "export_baked_vmd", 0),
    "mmdm_action_quit": ("mmdm_menu_file", "quit", 0),
    "mmdm_action_undo": ("mmdm_menu_edit", "undo", 0),
    "mmdm_action_redo": ("mmdm_menu_edit", "redo", 0),
    "mmdm_action_keypose": ("mmdm_menu_edit", "keypose", 0),
    "mmdm_action_view_viewport": ("mmdm_menu_view", "toggle_viewport", 0),
    "mmdm_action_view_timeline": ("mmdm_menu_view", "toggle_timeline", 0),
    "mmdm_action_view_panels": ("mmdm_menu_view", "toggle_panels", 0),
    # ★ 票 09 ★：清单**新增**了一项（View → 物理预览；旧 14 项一字不改）——本文件的判据一个字没动
    #   （它跑的是 profile=none 的会话：见下面 two_commands 的注）。
    "mmdm_action_view_physics": ("mmdm_menu_view", "toggle_physics", 0),
    # ★ 票 10 ★：清单**新增**了一项（View → 对齐会话相机；旧 15 项一字不改）—— 本文件的判据一个字没动
    #   （它跑的是导出那条路；导航**不进**导出，那正是票 10 的纪律之一）。
    "mmdm_action_view_align_camera": ("mmdm_menu_view", "align_camera", 0),
    "mmdm_action_help_usage": ("mmdm_menu_help", "help_usage", 0),
    "mmdm_action_help_about": ("mmdm_menu_help", "help_about", 0),
}

ACTION_LINE = re.compile(
    r"^\[OK\]\s+window action (?P<name>\S+) found=1 objectName=(?P<objectName>\S+) "
    r"menu=(?P<menu>\S+) command=(?P<command>\S+) ticket=(?P<ticket>\d+) label=(?P<label>.*)$")
STATUS_LINE = re.compile(
    r"^\[STATUS\] window op (?P<index>\d+) path=(?P<path>\S*) from_queue=(?P<from_queue>[01]) "
    r"statusbar=(?P<statusbar>.*)$")
DIALOG_LINE = re.compile(
    r"^\[DIALOG\] kind=(?P<kind>\S+) what='(?P<what>.*?)' filter='(?P<filter>.*?)' "
    r"source=(?P<source>\S+) path=(?P<path>.*)$")
# 结论里的三笔账（**唯一**一份拼写：src/gui/app_session.cpp 的导出那一段）。
PRODUCT = re.compile(r"产物 (?P<bytes>\d+) 字节 sha256=(?P<sha>[0-9a-f]{64})")
MOTION = re.compile(r"物化 (?P<bytes>\d+) 字节 sha256=(?P<sha>[0-9a-f]{64})，唯一编码器 "
                    r"reproduce_motion；与源动作逐字节相同=(?P<same>[01])")
PARAMS = re.compile(r"参数：(?P<params>.*?)）；")
SHA256 = re.compile(r"^[0-9a-f]{64}$")

# ---------------------------------------------------------------- 小工具
def absolute(relative):
    return os.path.join(ROOT, relative.replace("/", os.sep))


def sha256_of(relative):
    with open(absolute(relative), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def listing(relative):
    """目录里此刻有什么（**不含**目录自身）；不在盘上 ⇒ 空集合。"""
    path = absolute(relative)
    if not os.path.isdir(path):
        return set()
    return set(os.listdir(path))


def work(name):
    """TMP 里的一个干净产物路径（**仓库相对**：交给 exe 的路径不许是绝对盘符）。"""
    os.makedirs(TMP_ABS, exist_ok=True)
    path = os.path.join(TMP_ABS, name)
    if os.path.isfile(path):
        os.remove(path)
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    return TMP + "/" + name


def cli_exe():
    """同一个构建目录里的 CLI（与 GUI **同一个 exe 目录**：两边的算子注册表是同一份）。"""
    return os.path.join(os.path.dirname(gui_environment().exe), "mmdm.exe")


def run_cli(*argv, **kwargs):
    """跑同一个构建目录里的那个 exe（默认 = CLI 的 mmdm.exe；exe=<mmdm_gui.exe> 时走 GUI 的 CLI 模式）。"""
    timeout = kwargs.pop("timeout", 1800)
    exe = kwargs.pop("exe", None) or cli_exe()
    if kwargs:
        raise TypeError("run_cli 收到多余的关键字参数：%r" % (kwargs,))
    environment = gui_environment()
    env = dict(os.environ)
    env["PATH"] = environment.qt_bin + os.pathsep + env.get("PATH", "")
    env["QT_QPA_PLATFORM"] = "offscreen"
    return subprocess.run([exe, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env, cwd=ROOT)


def cli_materialize_motion(model, motion, out):
    """CLI 侧把**同一个会话的动作**物化出来（唯一编码器 reproduce_motion：--project-write-motion）。

    为什么需要它：GUI 交给算子的动作是**会话里那份**（工程文件那条路根本没有源 VMD），而真实动作
    （.dsh/lamb/lamb-long.vmd）**不能**逐字节复现（会话的载体自检 matches_source=0）—— 于是"CLI 那条
    命令"要喂的是**同一批字节**，而不是源文件。这一条用的是**同一条**编码器：TimelineSession::
    write_motion_bytes（--project-write-motion 那条路与窗口那条路调的是同一个函数）。
    """
    dump = work("cli-motion/materialize.json")
    os.makedirs(os.path.dirname(absolute(dump)), exist_ok=True)
    # ★ 这一步是 **mmdm_gui.exe** 的无头时间轴模式（--timeline-dump / --project-write-motion 是 GUI 的旗标），
    #   不是 mmdm.exe 的算子前端 —— 两个 exe 都在同一个构建目录里，算子注册表是同一份。
    return run_cli("--timeline-dump", dump, "--model", model, "--motion", motion,
                   "--profile", "none", "--timeline-scrub", "0", "--project-write-motion", out,
                   exe=gui_environment().exe)


def cli_bake(model, motion, out_dir, start, end):
    """CLI 的 `bake`：与 GUI 的导出**同一条算子、同一批参数语义**（--physics off 对应会话的 profile=none）。"""
    shutil.rmtree(absolute(out_dir), ignore_errors=True)
    return run_cli("bake", "--model", model, "--motion", motion, "--output-dir", out_dir,
                   "--start", str(start), "--end", str(end), "--physics", "off")


def export_step(proc, index=None):
    """导出那一条 [STEP]（默认取最后一条）。"""
    return one_step(proc, index) if index is not None else steps(proc)[-1]


def product_fields(step):
    match = PRODUCT.search(step["message"])
    return None if match is None else match.groupdict()


def motion_fields(step):
    match = MOTION.search(step["message"])
    return None if match is None else match.groupdict()


def params_text(step):
    match = PARAMS.search(step["message"])
    return None if match is None else match.group("params")


def two_commands(model, motion, product, cli_dir, start, end):
    """票面要贴的那两条命令（判据红了的时候原样印出来，省得人去猜跑的是什么）。

    ★ 票 09 ★：GUI 那一条前面多了 --profile none —— 本文件的判据是"导出 = **这个会话**那一份"，
    而票 09 把**窗口的默认**换成了物理 on（--profile 不给时的默认）。本文件判的是 none → --physics off
    那一条映射（票 05 立的），所以它显式把会话置成 none：区间（真资产 0..7191 帧的整段烘焙）与代价
    因此一个字都没变。物理 on 那一条映射的逐字节判据在 tests/test_65_physics_in_the_window.py。
    """
    return ("  GUI : mmdm_gui.exe --window-probe --profile none --window-op open-model:%s \\\n"
            "                     --window-op open-motion:%s --window-op export-baked-vmd:%s\n"
            "  CLI : mmdm.exe bake --model %s --motion %s --output-dir %s --start %d --end %d --physics off"
            % (model, motion, product, model, motion, cli_dir, start, end))


# ---------------------------------------------------------------- 判据函数（正控与两条反证共用）
def assert_exported_product(test, proc, product, expected_sha256, dir_before=None, source_sha=None,
                            note=""):
    """★ 正控与**两条反证共用**的判据函数（票面要求）★

    一次成功的导出必须同时做到六件事（每一条都是一个独立的断言，红在哪一条一眼看得见）：
      ① 结论是 ok=1 + status=ok（不静默失败）；
      ② 结论自报的账：产物那一笔（字节数 > 0 + sha256 是 64 位十六进制）在 message 里；
      ③ **盘上**那份：文件真的在、**字节数非零**、字节数 == 自报的、sha256（Python 自己算）== 自报的
         —— ★ 反证 B（写盘失败被吞掉：ok=1 但不写文件）就红在这一条 ★；
      ④ 与**期望的** sha256 逐字节相同（期望值来自 CLI 那条命令的产物 —— 不是被测实现自己说的）
         —— ★ 反证 A（跳过烘焙算子、走未烘焙的 FK 直出）就红在这一条 ★；
      ⑤ 源 PMX / 源 VMD 逐位不变（source_sha 是导出**之前**用 Python 算的）；
      ⑥ 产物目录里**只有**产物那一个文件落下（没有 <path>.part 残留、没有 manifest.json）。
    """
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["op"], "export-baked-vmd:" + product, "最后一条 op 不是这次导出：%s" % step["raw"])
    test.assertEqual(step["ok"], "1", "导出必须 ok=1：%s\n%s" % (step["raw"], note))
    test.assertEqual(step["status"], "ok", step["raw"])
    fields = product_fields(step)
    test.assertIsNotNone(fields, "结论里没有报出产物那一笔账（字节数 + sha256）：%s" % step["raw"])
    reported_bytes = int(fields["bytes"])
    reported_sha = fields["sha"]
    test.assertRegex(reported_sha, SHA256, "自报的 sha256 不是 64 位小写十六进制：%s" % step["raw"])
    # ③ 盘上那份（★ 反证 B 的落点：产物必须存在且字节数非零 ★）
    path = absolute(product)
    test.assertTrue(os.path.isfile(path),
                    "产物**不在盘上**：%s（期望 sha256=%s）\n%s\n%s" % (product, expected_sha256, note, blob[-4000:]))
    size = os.path.getsize(path)
    test.assertGreater(size, 0, "产物的字节数是 0（**空文件不是绿**）：%s" % product)
    test.assertEqual(size, reported_bytes,
                     "自报 %d 字节，盘上是 %d 字节：%s" % (reported_bytes, size, step["raw"]))
    actual_sha = sha256_of(product)
    test.assertEqual(actual_sha, reported_sha, "自报的 sha256 与盘上那份不同：%s" % step["raw"])
    # ④ 与**期望的** sha256 逐字节相同（★ 反证 A 的落点 ★）
    test.assertEqual(actual_sha, expected_sha256,
                     "GUI 的产物与 CLI 那条命令的产物**不是逐字节相同**：\n  GUI %s\n  CLI %s\n%s\n%s"
                     % (actual_sha, expected_sha256, note, step["raw"]))
    # ⑤ 源文件逐位不变
    if source_sha:
        for relative, digest in source_sha.items():
            test.assertEqual(sha256_of(relative), digest,
                             "导出把源文件改了：%s（这一条是票面的「一个字节都不动」）：%s"
                             % (relative, step["raw"]))
    # ⑥ 只有产物那一个文件落下
    if dir_before is not None:
        after = listing(os.path.dirname(product))
        extra = sorted(after - dir_before)
        test.assertEqual(extra, [os.path.basename(product)],
                         "产物目录里多出来的东西不止产物那一个（.part 残留 / manifest 落错地方？）：%s\n%s"
                         % (extra, step["raw"]))
    return step


def assert_named_refusal(test, proc, words=(), path=None, product=None, source_sha=None):
    """失败路径的判据（形状与票 60 的 assert_named_refusal **同一套**四条）：

      ① ok=0 + status=refused（**不静默成功**）；② 点名文本里含约定的词（文件名 / 原因 / 怎么办）；
      ③ rc **非零**；④ **不留半个产物**：产物不在盘上、也没有 <product>.part，源文件逐位不变。
    """
    blob = text_of(proc)
    step = export_step(proc)
    test.assertEqual(step["ok"], "0", "失败的动作必须 ok=0（不许静默成功）：%s" % step["raw"])
    test.assertEqual(step["status"], "refused", "失败的动作必须点名拒绝：%s" % step["raw"])
    test.assertNotEqual(proc.returncode, 0, "点名拒绝了，可是 rc=0（失败不许看起来像绿）：\n%s" % blob)
    for word in words:
        test.assertIn(word, step["message"],
                      "点名文本里没有 %r（要求：文件名 + 原因 + 怎么办）：%s" % (word, step["raw"]))
    if path is not None:
        test.assertIn(path, step["message"], "点名文本里没有那个路径 %r：%s" % (path, step["raw"]))
    if product is not None:
        test.assertFalse(os.path.exists(absolute(product)), "失败留下了半个产物：%s" % product)
        test.assertFalse(os.path.exists(absolute(product + ".part")),
                         "失败留下了临时文件：%s.part" % product)
    if source_sha:
        for relative, digest in source_sha.items():
            test.assertEqual(sha256_of(relative), digest, "被拒绝的导出动了源文件：%s" % relative)
    return step

# ---------------------------------------------------------------- ① 与 CLI 逐字节对账（正控）
class ProductMatchesTheCliByteForByteTest(unittest.TestCase):
    """★ 票面第 2 条 ★：同一模型 + 同一动作 + 同一 profile / substeps / 起始帧下，GUI 产物 sha256 ==
    CLI 那条命令产物的 sha256（两条命令都印在断言消息里；期望值来自 CLI 的产物，不是被测实现自报的）。"""

    @classmethod
    def setUpClass(cls):
        # 产物落在一个**专用子目录**里：这样"产物目录里只多了产物那一个文件"这条判据不会被
        # 本模块别的用例（菜单那一项、真资产那两条）写出来的文件污染。
        cls.product = work("one/gui-product.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.cli_dir = TMP + "/cli-out"
        cls.dir_before = listing(TMP + "/one")
        # 源文件的期望 sha256：导出**之前**由 Python 自己算（判据不许从被测实现里抄）。
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "export-baked-vmd:" + cls.product)
        cls.blob = text_of(cls.proc)
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.cli_dir, 0, FIXTURE_END)
        cls.cli_product = cls.cli_dir + "/" + CLI_PRODUCT_NAME
        cls.cli_sha = sha256_of(cls.cli_product) if os.path.isfile(absolute(cls.cli_product)) else ""
        cls.note = two_commands(FIXTURE_MODEL, FIXTURE_MOTION, cls.product, cls.cli_dir, 0, FIXTURE_END)

    def test_the_probe_is_green(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        self.assertNotIn("[FAIL]", self.blob)

    def test_the_cli_bake_is_green_and_wrote_its_own_product(self):
        """CLI 那条命令自己必须绿（否则"逐字节对账"就没有第二份可比的东西）。"""
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        self.assertTrue(os.path.isfile(absolute(self.cli_product)), text_of(self.cli))
        self.assertRegex(self.cli_sha, SHA256, text_of(self.cli))

    def test_the_gui_product_is_byte_identical_to_the_cli_product(self):
        """★ 头号判据 ★（两条反证共用这个函数：A 红在第 ④ 条、B 红在第 ③ 条）。"""
        step = assert_exported_product(self, self.proc, self.product, self.cli_sha,
                                       dir_before=self.dir_before, source_sha=self.source_sha,
                                       note=self.note)
        fields = product_fields(step)
        print("[T63] GUI 产物 %s %s 字节 sha256=%s" % (self.product, fields["bytes"], fields["sha"]))
        print("[T63] CLI 产物 %s %s 字节 sha256=%s"
              % (self.cli_product, os.path.getsize(absolute(self.cli_product)), self.cli_sha))
        print("[T63] 同一个 sha256=%s（两条命令：\n%s）" % (self.cli_sha, self.note))

    def test_the_source_pmx_and_vmd_are_untouched(self):
        """★ 票面第 1 条 ★：导出前后源 VMD / 源 PMX 一个字节都不动。"""
        for relative, digest in self.source_sha.items():
            self.assertEqual(sha256_of(relative), digest, "源文件被改了：%s" % relative)

    def test_only_the_product_landed_in_the_product_directory(self):
        """★ 票面第 1 条的另一半 ★：产物只有一个 VMD（没有 .part、没有 manifest.json）。"""
        extra = sorted(listing(TMP + "/one") - self.dir_before)
        self.assertEqual(extra, [os.path.basename(self.product)],
                         "产物目录里多出来的东西不止产物那一个：%s" % extra)
        self.assertFalse(os.path.exists(absolute(self.product + ".part")), "留下了 .part")

    def test_the_outcome_reports_the_operator_entry_and_the_parameter_semantics(self):
        """经**算子入口**跑（run_operator）—— 与 CLI 同一条路、同一批参数语义。"""
        step = export_step(self.proc)
        self.assertIn('run_operator("bake")', step["message"], step["raw"])
        params = params_text(step)
        self.assertIsNotNone(params, step["raw"])
        for expected in ("model='%s'" % FIXTURE_MODEL, "physics='off'", "start='0'",
                         "end='%d'" % FIXTURE_END, "motion='", "output-dir='" ):
            self.assertIn(expected, params, "参数里没有 %r：%s" % (expected, params))
        self.assertEqual(step["state_fields"]["has_motion"], "1", step["raw"])

    def test_the_motion_handed_to_the_operator_is_the_session_motion_byte_for_byte(self):
        """交给算子的动作 = **这个会话的动作**（物化出来的那份）—— 夹具上它与源 VMD 逐字节相同。"""
        fields = motion_fields(export_step(self.proc))
        self.assertIsNotNone(fields, export_step(self.proc)["raw"])
        self.assertEqual(fields["same"], "1", "夹具的会话动作应当能逐字节复现源 VMD：%s" % fields)
        self.assertEqual(fields["sha"], sha256_of(FIXTURE_MOTION),
                         "物化出来的动作与源 VMD 不是同一批字节：%s" % fields)
        self.assertGreater(int(fields["bytes"]), 0, fields)

    def test_the_operator_own_log_lines_are_printed_verbatim(self):
        """算子自己的日志行原样在探针输出里（与 CLI 打的是同一批）—— "真的跑了同一个算子"的字据。"""
        lines = [line for line in self.blob.splitlines() if line.startswith("[INFO] bake:")]
        self.assertGreaterEqual(len(lines), 5, "算子的 [INFO] 行没打出来：\n%s" % self.blob)
        wrote = [line for line in lines if "wrote" in line and "_baked.vmd" in line]
        self.assertTrue(wrote, "算子的「写出」那一行没打出来：\n%s" % "\n".join(lines))
        self.assertIn(self.cli_sha, wrote[0], "算子自报的 sha256 与盘上/CLI 的不一致：%s" % wrote[0])

    def test_the_status_bar_reports_the_product_path_and_its_byte_count(self):
        """★ 票面第 5 条（状态栏报产物路径与字节数）★ —— 读的是**活控件**（[STATUS] 行）。"""
        status = None
        for line in self.proc.stdout.splitlines():
            match = STATUS_LINE.match(line.strip())
            if match is not None:
                status = match.groupdict()
        self.assertIsNotNone(status, self.blob)
        self.assertTrue(status["statusbar"].startswith("会话："),
                        "成功时状态栏仍以会话状态那一行开头（票 01 的契约不动）：%s" % status)
        fields = product_fields(export_step(self.proc))
        self.assertIn(self.product, status["statusbar"], status)
        self.assertIn(fields["bytes"] + " 字节", status["statusbar"], status)
        self.assertIn(self.cli_sha, status["statusbar"], status)

    def test_the_menu_item_goes_through_the_same_command_with_an_injected_answer(self):
        """菜单那一项（trigger）与探针的 op 走**同一条命令**：注入答案之后产物照样与 CLI 逐字节相同。"""
        product = work("one/from-menu.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = export_step(proc)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        self.assertEqual(step["log_delta"], "1", "这一项必须让命令日志长**恰好一行**：%s" % step["raw"])
        self.assertEqual(sha256_of(product), self.cli_sha,
                         "菜单那一项的产物与 CLI 的产物不同：\n%s" % step["raw"])
        self.assertFalse(os.path.exists(absolute(product + ".part")), "留下了 .part")
        dialogs = [line for line in blob.splitlines() if line.startswith("[DIALOG]")]
        self.assertEqual(len(dialogs), 1, blob)
        self.assertIn("kind=export-baked-vmd", dialogs[0], dialogs[0])
        self.assertIn("*.vmd", dialogs[0], dialogs[0])

# ---------------------------------------------------------------- ② 工程文件那条路（动作内嵌）
class ProjectSessionExportsTheSameBytesTest(unittest.TestCase):
    """★ 票面第 3 条 ★：从**工程文件**打开的会话（动作内嵌）也能导出，且与"模型 + 动作"那条路在
    **同一次输入**下**逐字节相同**（两条路共同的期望值是 CLI 那条命令的产物）。"""

    @classmethod
    def setUpClass(cls):
        cls.project = work("session.project.json")
        seed = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION, "frame:5",
                         "save-project:" + cls.project)
        if seed.returncode != 0:
            raise AssertionError("造不出「打开工程」要用的那份工程文件：\n%s" % text_of(seed))
        cls.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                          FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}
        cls.from_project = work("from-project.vmd")
        cls.direct = work("direct.vmd")
        cls.proc_project = run_probe("open-project:" + cls.project,
                                     "export-baked-vmd:" + cls.from_project)
        cls.proc_direct = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                                    "export-baked-vmd:" + cls.direct)
        cls.cli_dir = TMP + "/cli-out-project"
        cls.cli = cli_bake(FIXTURE_MODEL, FIXTURE_MOTION, cls.cli_dir, 0, FIXTURE_END)
        cls.cli_product = cls.cli_dir + "/" + CLI_PRODUCT_NAME
        cls.cli_sha = sha256_of(cls.cli_product) if os.path.isfile(absolute(cls.cli_product)) else ""
        cls.note = two_commands(FIXTURE_MODEL, FIXTURE_MOTION, cls.from_project, cls.cli_dir,
                                0, FIXTURE_END)

    def test_both_paths_are_green(self):
        self.assertEqual(self.proc_project.returncode, 0, text_of(self.proc_project))
        self.assertEqual(self.proc_direct.returncode, 0, text_of(self.proc_direct))
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))

    def test_the_project_session_export_is_byte_identical_to_the_cli_product(self):
        assert_exported_product(self, self.proc_project, self.from_project, self.cli_sha,
                                source_sha=self.source_sha, note=self.note)

    def test_the_two_gui_paths_agree_byte_for_byte(self):
        """同一次输入（同一模型 + 同一动作）：**工程文件**那条路 == **模型 + 动作**那条路。"""
        first = sha256_of(self.from_project)
        second = sha256_of(self.direct)
        self.assertEqual(first, second,
                         "工程文件那条路与模型+动作那条路导出的字节不同：\n  工程 %s\n  直接 %s\n%s\n%s"
                         % (first, second, export_step(self.proc_project)["raw"],
                            export_step(self.proc_direct)["raw"]))
        self.assertEqual(first, self.cli_sha, "两条 GUI 路都与 CLI 的产物不同：%s" % first)

    def test_the_project_session_names_the_resolved_model_and_still_calls_the_operator_entry(self):
        step = export_step(self.proc_project)
        params = params_text(step)
        self.assertIsNotNone(params, step["raw"])
        self.assertIn("physics='off'", params, params)
        self.assertIn("single-joint-pendulum.pmx", params, params)
        self.assertIn('run_operator("bake")', step["message"], step["raw"])
        self.assertEqual(step["state_fields"]["from_project"], "1", step["raw"])
        # 工程文件那条路**没有**源动作文件路径（动作内嵌在文件里）⇒ 交给算子的动作只能是会话里那份。
        fields = motion_fields(step)
        self.assertIsNotNone(fields, step["raw"])
        self.assertEqual(fields["sha"], sha256_of(FIXTURE_MOTION),
                         "工程文件那条路物化出来的动作与源 VMD 不同（同一次输入应当同一批字节）：%s" % fields)


# ---------------------------------------------------------------- ③ 失败路径（点名 + rc 非零 + 不留半个产物）
class FailurePathsTest(unittest.TestCase):
    """票面第 4 条：没有会话 / 没有动作 / 目标目录不存在 / 路径是目录 / 路径被占用（写盘失败）/ 注入队列空 /
    没注入就点菜单 ⇒ 全部**点名 + rc 非零 + 不留半个产物**；被拒绝时源文件与源动作逐位不变。"""

    def setUp(self):
        self.source_sha = {FIXTURE_MODEL: sha256_of(FIXTURE_MODEL),
                           FIXTURE_MOTION: sha256_of(FIXTURE_MOTION)}

    def test_without_a_session_is_refused_by_name(self):
        product = work("no-session.vmd")
        proc = run_probe("export-baked-vmd:" + product)
        step = assert_named_refusal(self, proc, words=("还没有会话",), product=product,
                                    source_sha=self.source_sha)
        self.assertEqual(step["state_fields"]["has_session"], "0", step["raw"])

    def test_without_a_motion_is_refused_by_name(self):
        """只有模型、没有动作 ⇒ 点名拒绝（烘焙的是**这个会话的动作**）。"""
        product = work("no-motion.vmd")
        proc = run_probe("open-model:" + FIXTURE_MODEL, "export-baked-vmd:" + product)
        step = assert_named_refusal(self, proc, words=("还没有动作",), product=product,
                                    source_sha=self.source_sha)
        self.assertEqual(step["state_fields"]["has_model"], "1", step["raw"])
        self.assertEqual(step["state_fields"]["has_motion"], "0", step["raw"])

    def test_a_target_directory_that_does_not_exist_is_refused_by_name(self):
        """目标目录不在 ⇒ 点名拒绝，**不替你建目录**，也不留半个产物。"""
        missing_dir = TMP + "/no-such-dir-anywhere"
        shutil.rmtree(absolute(missing_dir), ignore_errors=True)
        product = missing_dir + "/half.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product)
        assert_named_refusal(self, proc, words=("目录", "不存在", "不留"), path=product,
                             product=product, source_sha=self.source_sha)
        self.assertFalse(os.path.isdir(absolute(missing_dir)),
                         "这一层不该替人建目录：%s" % missing_dir)

    def test_a_target_that_is_a_directory_is_refused_by_name(self):
        product = work("target-is-a-dir.vmd")
        os.makedirs(absolute(product), exist_ok=True)
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:" + product)
        assert_named_refusal(self, proc, words=("目录", "写不进去"), path=product,
                             source_sha=self.source_sha)
        self.assertTrue(os.path.isdir(absolute(product)), "被拒绝的导出动了那个目录：%s" % product)
        self.assertEqual(os.listdir(absolute(product)), [], "被拒绝的导出往那个目录里写了东西")

    def test_a_target_that_cannot_be_written_is_refused_and_leaves_nothing(self):
        """★ 写盘失败（路径被占用：目标是一个只读文件）★ —— 点名 + rc 非零 + **不留半个产物**，
        盘上原来那个文件一个字节都没动。"""
        product = work("read-only.vmd")
        with open(absolute(product), "wb") as handle:
            handle.write(b"preexisting bytes that must survive a refused export")
        before = sha256_of(product)
        os.chmod(absolute(product), stat.S_IREAD)
        try:
            proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                             "export-baked-vmd:" + product)
            step = assert_named_refusal(self, proc, words=("不留半个产物",), path=product,
                                        source_sha=self.source_sha)
            self.assertEqual(sha256_of(product), before,
                             "被拒绝的导出把原来那个文件改了：%s" % step["raw"])
        finally:
            os.chmod(absolute(product), stat.S_IWRITE | stat.S_IREAD)
        self.assertFalse(os.path.exists(absolute(product + ".part")), "留下了 .part 临时文件")

    def test_a_target_directory_that_does_not_exist_is_refused_by_the_dialog_wrapper_too(self):
        """★ 与票 02 的包装器**同一套**检查 ★：注入一个"目录不在"的答案 ⇒ 包装器在交出去之前点名拒绝
        （DIALOG 行的 source=queue-rejected 是结构化的字据，不只看那句人话）。"""
        missing_dir = TMP + "/wrapper-no-such-dir"
        shutil.rmtree(absolute(missing_dir), ignore_errors=True)
        product = missing_dir + "/half.vmd"
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "export-baked-vmd:",
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        step = assert_named_refusal(self, proc, words=("文件对话框", "目录", "不存在"), path=product,
                                    product=product, source_sha=self.source_sha)
        dialogs = [line for line in text_of(proc).splitlines() if line.startswith("[DIALOG]")]
        self.assertEqual(len(dialogs), 1, text_of(proc))
        self.assertIn("kind=export-baked-vmd", dialogs[0], dialogs[0])
        self.assertIn("source=queue-rejected", dialogs[0], dialogs[0])
        self.assertFalse(os.path.isdir(absolute(missing_dir)), missing_dir)
        self.assertEqual(step["state_fields"]["has_motion"], "1", step["raw"])

    def test_an_empty_answer_queue_is_a_named_refusal(self):
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": ";"})
        step = assert_named_refusal(self, proc, words=("答案队列**空了**", "不许静默当成「用户取消了」"),
                                    source_sha=self.source_sha)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        self.assertEqual(step["log_delta"], "1", step["raw"])

    def test_a_headless_menu_click_without_an_injection_refuses_by_name(self):
        """没注入 + offscreen ⇒ **点名拒绝**（绝不弹模态框）：菜单那一项也一样。"""
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd")
        step = assert_named_refusal(self, proc, words=("$MMDM_FILE_DIALOG_ANSWERS", "platform=offscreen",
                                                       "绝不"), source_sha=self.source_sha)
        self.assertEqual(step["command"], "export_baked_vmd", step["raw"])
        self.assertEqual(step["log_delta"], "1", step["raw"])

# ---------------------------------------------------------------- ④ 契约不动 / 台账
def action_lines(proc):
    out = {}
    for line in proc.stdout.splitlines():
        match = ACTION_LINE.match(line.strip())
        if match:
            out[match.group("name")] = match.groupdict()
    return out


class ContractTest(unittest.TestCase):
    """票面第 5 条：动作清单只有那一格从 5 变 0；--smoke-test 仍 key widgets=13/13；
    --window-probe 的「每条 trigger 恰好一行」继续；新 op 写进语法与 --help。"""

    def test_the_action_ledger_only_changed_the_one_ticket_number(self):
        proc = run_probe("trigger:mmdm_action_new_project")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        found = action_lines(proc)
        expected = set(ACTIONS)
        self.assertEqual(expected - set(found), set(),
                         "窗口里少了这些动作：%s\n%s" % (sorted(expected - set(found)), blob))
        self.assertEqual(set(found) - expected, set(),
                         "窗口里多出这些动作（本文件的名单要跟上）：%s\n%s"
                         % (sorted(set(found) - expected), blob))
        for name, fields in found.items():
            menu, command, ticket = ACTIONS[name]
            self.assertEqual(fields["menu"], menu, "%s 挂错菜单：%s" % (name, fields))
            self.assertEqual(fields["command"], command, "%s 接错命令：%s" % (name, fields))
            self.assertEqual(int(fields["ticket"]), ticket, "%s 的票号台账不对：%s" % (name, fields))
            self.assertNotIn("（票", fields["label"], "%s 的显示文本里有化石后缀：%s" % (name, fields))
        # 票 05 之后 14 项**全都**实现了（票 01 立的"未实现项不是死项"这条规矩这一轮用完了）。
        # ★ 票 10 ★：16 项（票 10 **新加**了「对齐会话相机」；旧 15 项一字不改）。
        # ★ 票 09 ★：15 项（票 09 **新加**了「物理预览」；旧 14 项一字不改）。
        self.assertEqual(len([n for n, s in ACTIONS.items() if s[2] == 0]), 16,
                         "票 10 之后应当 16 项 ticket=0（旧 15 项 + 新的对齐会话相机）")
        self.assertIn("ticket=0 label=导出烘焙 VMD", blob, blob)

    def test_the_smoke_test_contract_is_untouched(self):
        proc = run_raw("--smoke-test")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        self.assertIn("key widgets=13/13", blob)
        self.assertIn("menus=File,Edit,View,Help", blob)

    def test_the_new_op_is_named_in_the_grammar_and_in_the_help(self):
        proc = run_raw("--window-probe", "--window-op", "bogus-op:text")
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 2, blob)
        self.assertIn("export-baked-vmd:<path>", blob,
                      "未知 op 的报错里要给出**完整**语法（新 op 没被登记会看不见）：\n%s" % blob)
        helped = run_raw("--help")
        self.assertIn("export-baked-vmd:<path>", text_of(helped),
                      "--help 里没写这个 op：\n%s" % text_of(helped))

    def test_the_export_action_is_wired_and_logs_exactly_one_line(self):
        """摘掉那一处 connect ⇒ 这一条当场红（"每条 trigger 恰好一行"这条判据继续有效）。"""
        product = work("contract/menu.vmd")
        os.makedirs(os.path.dirname(absolute(product)), exist_ok=True)
        proc = run_probe("open-model:" + FIXTURE_MODEL, "open-motion:" + FIXTURE_MOTION,
                         "trigger:mmdm_action_export_baked_vmd",
                         env={"MMDM_FILE_DIALOG_ANSWERS": product})
        blob = text_of(proc)
        self.assertEqual(proc.returncode, 0, blob)
        step = export_step(proc)
        self.assertEqual(step["action"], "mmdm_action_export_baked_vmd", step["raw"])
        self.assertEqual(step["ok"], "1", step["raw"])
        self.assertEqual(step["log_delta"], "1", step["raw"])
        self.assertTrue(os.path.isfile(absolute(product)), blob)


# ---------------------------------------------------------------- ⑤ 真资产（miku + lamb-long）
class RealAssetsTest(unittest.TestCase):
    """★ 票面第 6 条 ★：.dsh/tda/miku.pmx（206 根骨）+ .dsh/lamb/lamb-long.vmd（活末帧 7191）真的导出
    一次并与 CLI 产物对账。require_miku() / require_lamb()：**缺了红**（不是 skip）。"""

    @classmethod
    def setUpClass(cls):
        cls.model = repo_relative(gt.require_miku())
        cls.motion = repo_relative(gt.require_lamb())
        cls.source_sha = {cls.model: sha256_of(cls.model), cls.motion: sha256_of(cls.motion)}
        cls.product = work("real/gui-real.vmd")
        os.makedirs(os.path.dirname(absolute(cls.product)), exist_ok=True)
        cls.proc = run_probe("open-model:" + cls.model, "open-motion:" + cls.motion,
                             "export-baked-vmd:" + cls.product)
        cls.blob = text_of(cls.proc)
        step = export_step(cls.proc)
        cls.end = int(step["state_fields"]["end"])
        cls.motion_fields = motion_fields(step) or {}
        # CLI 侧：先物化**同一批**动作字节（唯一编码器 reproduce_motion），再跑**同一条**算子。
        cls.materialized = TMP + "/real/session-motion.vmd"
        os.makedirs(os.path.dirname(absolute(cls.materialized)), exist_ok=True)
        cls.materialize = cli_materialize_motion(cls.model, cls.motion, cls.materialized)
        cls.cli_dir = TMP + "/real-cli-out"
        cls.cli = cli_bake(cls.model, cls.materialized, cls.cli_dir, 0, cls.end)
        cls.cli_product = cls.cli_dir + "/miku_baked.vmd"
        cls.cli_sha = sha256_of(cls.cli_product) if os.path.isfile(absolute(cls.cli_product)) else ""

    def test_the_gui_probe_is_green_and_reports_the_real_asset(self):
        self.assertEqual(self.proc.returncode, 0, self.blob)
        step = export_step(self.proc)
        self.assertEqual(step["state_fields"]["bones"], "206", step["raw"])
        self.assertEqual(step["state_fields"]["model"], "Tda式ミク・アペンド", step["raw"])
        self.assertGreater(self.end, 7000, step["raw"])

    def test_the_cli_materializes_the_same_motion_bytes_the_gui_handed_over(self):
        """★ "同一次输入"的字据 ★：CLI 侧物化出来的动作与 GUI 交给算子的那份**逐字节相同**。

        为什么需要这一步：真实动作**不能**逐字节复现（会话的载体自检 matches_source=0）⇒ 对账要喂的是
        **同一批字节**，而不是源文件（两份都走**同一条**编码器 reproduce_motion）。
        """
        self.assertEqual(self.materialize.returncode, 0, text_of(self.materialize))
        self.assertTrue(os.path.isfile(absolute(self.materialized)), text_of(self.materialize))
        self.assertNotEqual(self.motion_fields, {}, self.blob)
        self.assertEqual(sha256_of(self.materialized), self.motion_fields["sha"],
                         "CLI 物化出来的动作与 GUI 交给算子的不是同一批字节：\n  CLI %s\n  GUI %s"
                         % (sha256_of(self.materialized), self.motion_fields["sha"]))

    def test_the_real_export_is_byte_identical_to_the_cli_product(self):
        self.assertEqual(self.cli.returncode, 0, text_of(self.cli))
        note = ("  GUI : mmdm_gui.exe --window-probe --profile none --window-op open-model:%s \\\n"
                "                     --window-op open-motion:%s --window-op export-baked-vmd:%s\n"
                "  CLI : mmdm_gui.exe --timeline-dump <dump.json> --model %s --motion %s --profile none \\\n"
                "                     --timeline-scrub 0 --project-write-motion %s   （物化同一批动作字节）\n"
                "        mmdm.exe bake --model %s --motion %s --output-dir %s --start 0 --end %d --physics off"
                % (self.model, self.motion, self.product, self.model, self.motion, self.materialized,
                   self.model, self.materialized, self.cli_dir, self.end))
        step = assert_exported_product(self, self.proc, self.product, self.cli_sha,
                                       source_sha=self.source_sha, note=note)
        print("[T63] 真资产：GUI %s 字节 sha256=%s == CLI %s 字节 sha256=%s"
              % (product_fields(step)["bytes"], product_fields(step)["sha"],
                 os.path.getsize(absolute(self.cli_product)), self.cli_sha))


def repo_relative(path):
    """交给 exe 的路径尽量是**仓库相对**的（日志里不许出现绝对盘符）。跨盘符时原样用绝对路径。"""
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return path.replace(os.sep, "/")


if __name__ == "__main__":
    unittest.main(verbosity=2)




