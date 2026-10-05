#!/usr/bin/env python3
"""全量档（重的那一臂）：**真的**把同一个 target 链两次，比两个 exe 的 sha256。

为什么必须真的重链：便宜的那条（tests/test_85_link_determinism_flag.py）只判"开关在不在构建
系统生成的那张图里"。要让判据红在**产物**上，link.exe 就得真的跑两遍，而且两遍的输入完全相同
—— 同一批目标文件，只删掉 exe 让 ninja 重新链接。这正是打包前会真的发生的那件事：ninja 一旦
决定重新链接，MSVC 链接器默认把构建时刻写进 PE 头，于是同一个源码打出不同的 exe、不同的包，
而"两次打包逐位相同"因为两次之间 ninja 恰好是 no-op 仍然是绿的。一条只在什么都没发生时才成立
的判据就是空转的（docs/agents/test-disciplines.md §1.4）。

隔离：探针构建目录 = <repo>/build/link-probe/（build/ 被 .gitignore 覆盖），**不碰**
build/ 与 build/portable-build/。整跑是并行的：别的模块正在执行 build/mmdm.exe、正在读便携构建
那个 exe；把它们删掉再重链会造出与产品无关的偶发红。探针是同一份源码、同一套配置的独立构建，
走的是同一个入口 mise run build（vcvars + configure + ninja，别的什么都不做）。

读数要能自证不是空转（否则这条判据自己就会空转）：
  * 第一次是真冷构建（日志里必须有编译也有链接）；
  * 第二次**只有链接**（日志里每枚被判的 exe 各一次 Linking，且一条编译都没有）；
  * 两次的 exe 逐位相同 —— 少任何一条前提，这条判据都判不到"可复现"。

与便宜那条的关系：两条配对交付（形状臂 + 重链臂），缺一条就有一条坏法能空过去。
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TOOLS = os.path.join(ROOT, "tools")
for _path in (HERE, TOOLS):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import gui_cache_guard          # noqa: E402 —— 「这个构建目录开着 GUI 吗」的唯一实现
import hashing                   # noqa: E402 —— 唯一的 sha256 实现（只算字节；ADR-0016）
import portable_common as common   # noqa: E402 —— 发布物的构建名（唯一来源）

MISE = "mise"
BUILD_COMMAND = [MISE, "run", "build"]
DEV_BUILD_DIR = os.path.join(ROOT, "build")
PROBE_DIR = os.path.join(DEV_BUILD_DIR, "link-probe")
CACHE_NAME = "CMakeCache.txt"

#: 判的正是随包发布的那两个 exe（构建名 ← tools/portable_common.py 的那张唯一映射）。
JUDGED_EXES = (common.CLI_BUILD_NAME, common.GUI_BUILD_NAME)

BUILD_TIMEOUT = 3600
#: 两种读数都取自 ninja 自己的行（描述串由 CMake 写进 rules.ninja）：
#: 链接是 "Linking CXX executable <exe>"，编译是 "Building CXX object <obj>"。
LINK_LINE = re.compile(r"^\[\d+/\d+\] Linking CXX executable (\S+)", re.MULTILINE)
COMPILE_LINE = re.compile(r"^\[\d+/\d+\] Building CXX object (\S+)", re.MULTILINE)


def log_lines(text):
    return [line for line in (text or "").splitlines() if line.strip()]


def linked_exes(log):
    return {name.rstrip(";").strip().lower() for name in LINK_LINE.findall(log)}


def compiled_objects(log):
    return COMPILE_LINE.findall(log)


def tail(text, limit=40):
    lines = log_lines(text)
    return "\n".join(lines[-limit:])


def cache_value(build_dir, key):
    """CMakeCache.txt 里那个键的值（构建描述自己记下的配置，不是猜的）。"""
    path = os.path.join(build_dir, CACHE_NAME)
    if not os.path.isfile(path):
        return ""
    prefix = key + ":"
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if line.startswith(prefix) and "=" in line:
                return line.split("=", 1)[1].strip()
    return ""


def gui_enabled(build_dir):
    """这个构建目录开着 GUI 吗（缓存里有没有 GUI 的痕迹）。"""
    cache = os.path.join(build_dir, CACHE_NAME)
    if not os.path.isfile(cache):
        return False
    return bool(gui_cache_guard.gui_markers(cache))


def probe_env(build_dir=DEV_BUILD_DIR):
    """探针照抄被测构建的那套配置（Qt 根 / Python 前缀），因为"同一份源码"这句话要连配置一起算。
    没有 GUI 的构建就照旧声明一个没有 GUI 的探针（MMDM_GUI_OFF=1），免得自动解析多找一个 Qt。"""
    env = dict(os.environ)
    env["MMDM_BUILD_DIR"] = PROBE_DIR
    env["MMDM_PORTABLE_BUILD"] = "OFF"
    env.pop("MMDM_GUI_OFF", None)
    env.pop("MMDM_QT_ROOT", None)
    if gui_enabled(build_dir):
        env["MMDM_QT_ROOT"] = os.environ.get("MMDM_QT_ROOT") or cache_value(build_dir, "MMDM_QT_ROOT")
    else:
        env["MMDM_GUI_OFF"] = "1"
    if not env.get("MMDM_PYTHON_ROOT"):
        env["MMDM_PYTHON_ROOT"] = cache_value(build_dir, "MMDM_PYTHON_ROOT")
    return env


def run_build(env):
    """走那个唯一的构建入口（mise run build）。-> (rc, stdout+stderr)"""

    try:
        proc = subprocess.run(BUILD_COMMAND, cwd=ROOT, env=env,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=BUILD_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, "跑不动 %s：%s" % (" ".join(BUILD_COMMAND), exc)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def sha256_of(path):
    """盘上那些字节的 sha256（唯一实现 = tools/hashing.py；见 ADR-0016）。"""
    return hashing.sha256_file(path)


def digests(exes, build_dir=PROBE_DIR):
    found = {}
    for name in exes:
        path = os.path.join(build_dir, name)
        if os.path.isfile(path):
            found[name] = sha256_of(path)
    return found


def relink_once(exes, env):
    """删掉这些 exe 再走一次构建入口 —— 同一批目标文件，重新链接。-> (rc, 日志)"""
    removed = []
    for name in exes:
        path = os.path.join(PROBE_DIR, name)
        if os.path.isfile(path):
            os.remove(path)
            removed.append(name)
    rc, log = run_build(env)
    if rc != 0:
        log += "\n[INFO] 这次删掉的 exe：%s" % "、".join(removed)
    return rc, log


def mismatch_lines(first, second):
    """两次读数的差。**点名是哪个 exe**，并把两个摘要都打出来。"""
    lines = []
    for name in sorted(set(first) | set(second)):
        left, right = first.get(name), second.get(name)
        if left is None or right is None:
            lines.append("%s：两次里缺一次读数（第一次 %s，第二次 %s）"
                         % (name, left or "（没有这个文件）", right or "（没有这个文件）"))
        elif left != right:
            lines.append("%s：同一批目标文件、两次链接的**字节不同**（第一次 %s，第二次 %s）"
                         % (name, left, right))
    return lines


def comparison_problems(first, second, required):
    """判据本体。required = 这次必须判到的 exe（少一个就是没判到，不许静默放过）。"""
    problems = list(mismatch_lines(first, second))
    for name in required:
        if name not in first or name not in second:
            problems.append("%s 没有两次读数（第一次有=%r，第二次有=%r）：判据没落到它身上"
                            % (name, sorted(first), sorted(second)))
    return problems


class TheSameSourceLinksToTheSameBytesTest(unittest.TestCase):
    """探针冷构建一次，然后只删 exe 重链一次 —— 两枚 exe 的字节必须相同。"""

    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(shutil.rmtree, PROBE_DIR, ignore_errors=True)
        shutil.rmtree(PROBE_DIR, ignore_errors=True)
        cls.env = probe_env()
        cls.judged = [name for name in JUDGED_EXES]
        cls.rc_cold, cls.log_cold = run_build(cls.env)
        cls.first = digests(cls.judged)
        cls.rc_relink, cls.log_relink = relink_once(cls.judged, cls.env)
        cls.second = digests(cls.judged)

    def test_i_the_cold_build_really_compiled_and_linked_the_judged_exes(self):
        self.assertEqual(0, self.rc_cold,
                         "探针的冷构建没成功（rc=%s）：\n%s" % (self.rc_cold, tail(self.log_cold)))
        self.assertTrue(compiled_objects(self.log_cold),
                        "冷构建里一条编译都没有：这不是一次真构建（最后 30 行）：\n%s"
                        % tail(self.log_cold))
        cold = linked_exes(self.log_cold)
        self.assertTrue(self.first, "探针一个 exe 都没产出：这次读数什么也判不到（探针=%s）" % PROBE_DIR)
        self.assertIn(common.CLI_BUILD_NAME.lower(), cold,
                      "冷构建里没有 %s 的链接（mise run build 自己也会因为它不在而 rc=4）：\n%s"
                      % (common.CLI_BUILD_NAME, tail(self.log_cold)))
        for name in sorted(self.first):
            self.assertIn(name.lower(), cold,
                          "冷构建里没有 %s 的链接，可它在探针里是产物：\n%s"
                          % (name, tail(self.log_cold)))

    def test_ii_the_second_build_only_relinked(self):
        """反空转：第二次必须是**只重链**（每枚 exe 一次 Linking、零次编译）。"""
        self.assertEqual(0, self.rc_relink,
                         "重链那次没成功（rc=%s）：\n%s" % (self.rc_relink, tail(self.log_relink)))
        rebuilt = compiled_objects(self.log_relink)
        self.assertEqual([], rebuilt,
                         "重链那次又编译了 %d 个目标文件（%s）：那两次链的就不是同一批目标文件，"
                         "这次读数判不到链接可复现" % (len(rebuilt), "、".join(rebuilt[:5])))
        relinked = linked_exes(self.log_relink)
        for name in self.judged:
            if name in self.first:
                self.assertIn(name.lower(), relinked,
                              "重链那次没有 %s 的链接：什么也没发生就比了一遍字节：\n%s"
                              % (name, tail(self.log_relink)))

    def test_iii_the_two_links_are_byte_identical(self):
        problems = comparison_problems(self.first, self.second, [common.CLI_BUILD_NAME])
        self.assertEqual([], problems,
                         "\n".join(problems)
                         + "\n[INFO] 判到的 exe：%s；探针 = %s"
                         % ("、".join("%s=%s" % (k, v) for k, v in sorted(self.first.items()))
                            or "（一个都没有）", PROBE_DIR))

    def test_iv_the_judgement_can_tell_two_byte_streams_apart(self):
        """反证的替身：给判据两个**不同**的摘要，它必须红并点名是哪个 exe（否则它只会比相等）。"""
        same = {common.CLI_BUILD_NAME: "a" * 64}
        self.assertEqual([], comparison_problems(same, dict(same), [common.CLI_BUILD_NAME]),
                         "the positive control does not hold: two identical digests were judged red")
        other = {common.CLI_BUILD_NAME: "b" * 64}
        problems = comparison_problems(same, other, [common.CLI_BUILD_NAME])
        joined = "\n".join(problems)
        self.assertTrue(problems, "two different digests were judged the same: this criterion has no resolving power")
        self.assertIn(common.CLI_BUILD_NAME, joined, joined)


if __name__ == "__main__":
    unittest.main(verbosity=2)
