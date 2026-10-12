#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the sha256 anti-scatter guard on the tree the runner collects
"""全仓只有一份 sha256 实现 —— **两个面**各一份：这条守卫在**本仓这棵树**上真的跑，每条规则也真的会红。

判的是**测试机器那一半**（不是产品）：那条「全仓只有一份 sha256 实现」的守卫本身。它与
tests/test_60_sha256_single_implementation.py（快档那份，只在副本上跑）是同一台仪器的两半：**全量的裁决
在这里** —— 真树必须 rc=0，而且它要自报**扫了多少文件**、认了哪几条豁免；副本只是故障的载体，每条规则
都在副本上真的红一次（先红 → 修好 → 转绿），红的时候点名 文件:行 或那条登记。

两个面各自的唯一实现：Python 面是 tools/hashing.py，C++ 面是 src/core/sha256.{h,cpp}（从字节算那 64 位是一个
纯函数，不依赖任何上下文，所以它住在最底下那个公共叶子里）。规则：

* **[A] Python 面的未登记裸调用**：往副本里新写一份裸实现 ⇒ 红并点名 文件:行（那份文件今天一个字符都不在
  副本里，所以命中只能来自注入）。
* **[B] 登记的数量（双向）**：把某条豁免点名的文件多写一处 ⇒ 红；把它里面的一处换掉（登记比实测多）⇒ 也红。
* **[E] C++ 面的未登记实现**：往副本里新写一份**手写**实现（那份算法自己的常量 / 那个类名）或另一份实现
  来源（另一个库的 sha256）⇒ 红并点名 文件:行与形迹；把它改成"喂一遍那唯一一份实现"⇒ 转绿。
* **[C] 登记的对象**：把某条豁免（或某份不受数量约束的实现）点名的文件删掉 ⇒ 红并点名那条登记。
* **[D] 扫面为空**：由真树那条腿自报的条数兜住（面缩没了，守卫自己也有 [D]；这里把「扫了多少」写成前提）。

形状照 tests/test_scratch_files_have_one_root.py：真树一条腿 + 副本上的逐条故障臂。为什么住在**自检档**
（跑法 mise run test --tier self-test）：它判的是测试机器本身，快档与全量档都不收它。

为什么要有这一条：那条守卫过去只在**副本**上跑（快档那一份），于是真树红着也没人知道 —— 真树上曾有
一批裸实现散在十几个模块里，全是欠账。
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import tmp_root  # noqa: E402

GUARD = os.path.join(ROOT, "tools", "check_sha256_implementations.py")
PYTHON = sys.executable

#: 写进副本的行尾（一律 LF）：守卫读的是字节，行尾是这份判据自己造出来的。
NL = chr(10)

#: 守卫的扫面（它自己的契约）：这三棵树下的 *.py，而且是**盘上的文件**（不是 git 索引）。
SCAN_DIRS = ("tools", "tests", "scripts")
#: 要挡的那句话本身：拼出来写，免得这份判据自己成了守卫眼里的下一处裸实现。
BARE = "hashlib." + "sha256("
#: 注入那份第二实现的落点（副本里）。
INJECTED = "tools/a-second-implementation.py"
#: 副本的落点：用例的 scratch 只有一处（tmp_root.tmp_dir）。
COPY = tmp_root.tmp_dir("sha256-guard")
#: 那三棵树下至少得有这么多 .py，这条判据才不是空转（真树今天两百多份）。
SURFACE_FLOOR = 150
#: C++ 面那条腿的扫面（守卫自己的契约）：src/ 下的 *.cpp / *.h。
CXX_DIR = "src"
CXX_SUFFIXES = (".cpp", ".h")
#: src/ 下至少得有这么多份 .cpp/.h，C++ 面那条腿才不是空转（真树今天两百份）。
CXX_SURFACE_FLOOR = 100


#: 注入的那份「第二实现」：行号由它自己算出来，红里点名的就是那一个数。
SECOND = [
    "# a second implementation that must not be there",
    "import hashlib",
    "",
    "",
    "def fingerprint(blob):",
    "    return " + BARE + "blob).hexdigest()",
]
#: 那句话在 SECOND 里的行号。
SECOND_LINE = len(SECOND)

#: 注入的第二份**手写**实现：它在副本里那个落点今天一个字符都不在，所以命中只能来自注入。
CXX_INJECTED = "src/gui/a-second-implementation.cpp"
CXX_SECOND = [
    "#include <cstdint>",
    "",
    "struct Sha256 {",
    "    std::uint32_t h[8];",
    "};",
    "",
    "static const std::uint32_t kInit[8] = {0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,",
    "                                         0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u};",
]
#: 那份算法的初值向量在 CXX_SECOND 里的行号（红里点名的就是它）。
CXX_SECOND_LINE = next(number for number, line in enumerate(CXX_SECOND, 1) if "0x6a09e667" in line)
#: 注入的另一份**实现来源**（另一个库的 sha256）：它也只可能来自注入。
LIB_INJECTED = "src/gui/a-borrowed-implementation.cpp"
LIB_SECOND = [
    "#include <QtCore/QCryptographicHash>",
    "",
    "QByteArray borrowed(const QByteArray& bytes) {",
    "    return QCryptographicHash::hash(bytes, QCryptographicHash::Sha256).toHex();",
    "}",
]
LIB_SECOND_LINE = next(number for number, line in enumerate(LIB_SECOND, 1) if "QCryptographicHash::hash" in line)
#: 把注入的那一份改写成"喂一遍唯一那份实现"：这一个是**绿**的那条腿。
CXX_FIXED = [
    '#include "core/sha256.h"',
    "",
    "#include <string>",
    "#include <vector>",
    "",
    "std::string digest_of(const std::vector<std::uint8_t>& bytes) {",
    "    Sha256 hash;",
    "    if (!bytes.empty()) hash.update(bytes.data(), bytes.size());",
    "    return hash.hex_digest();",
    "}",
]


def run_guard(root, *options):
    """跑一次守卫：-> (rc, 它印出来的全部文本)。判的只有这两样（它内部怎么组织不管）。"""
    proc = subprocess.run([PYTHON, GUARD, "--root", root] + list(options), cwd=ROOT,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def listing():
    """守卫自报的两张名单（--list 的 [ALLOW] / [EXEMPT] 行）：-> (豁免表, 不受数量约束的那几个)。

    豁免表读的是它**印出来的**路径与「允许几处」，不是它的内部常量：副本要装的就是它点名的这些文件，
    于是登记表一改，副本跟着改（漏装会把 [C] 弄红，红里也说清了原因）。
    """
    rc, out = run_guard(ROOT, "--list")
    if rc != 0:
        raise AssertionError("the guard cannot even list its two tables (rc=%d):%s%s" % (rc, NL, out))
    allowed, exemptions = [], []
    for line in out.splitlines():
        match = re.match(r"\[EXEMPT\] (\S+) \(count=(\d+)\) -- (.+)$", line)
        if match:
            exemptions.append((match.group(1), int(match.group(2))))
        match = re.match(r"\[ALLOW\s*\] (\S+) ", line)
        if match:
            allowed.append(match.group(1))
    return exemptions, allowed


def surface_files():
    """那三棵树里的全部 .py（真树那条腿自报的条数用它：与守卫自己的扫面是同一份契约）。"""
    found = []
    for directory in SCAN_DIRS:
        for base, dirnames, names in os.walk(os.path.join(ROOT, directory)):
            dirnames[:] = [name for name in dirnames if name != "__pycache__"]
            for name in sorted(names):
                if name.endswith(".py"):
                    found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
    return sorted(found)


def cxx_surface_files():
    """src/ 下的全部 .cpp/.h（真树那条腿自报的条数用它：与守卫的扫面是同一份契约）。"""
    found = []
    for base, _dirnames, names in os.walk(os.path.join(ROOT, CXX_DIR)):
        for name in sorted(names):
            if name.endswith(CXX_SUFFIXES):
                found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, "/"))
    return sorted(found)


class Sha256GuardOnTheTreeTest(unittest.TestCase):
    """正控（真树 + 一份干净副本）+ 反证（每条规则都真的能红，红里点名 文件:行 或那条登记）。"""

    @classmethod
    def setUpClass(cls):
        #   副本只造一次：它只是**故障的载体**（真树的裁决在真树那条腿里），每条反证用完自己还原。
        cls.exemptions, cls.allowed = listing()
        cls.files = [path for path, _count in cls.exemptions] + list(cls.allowed)
        shutil.rmtree(COPY, ignore_errors=True)
        for rel in cls.files:
            cls._copy(rel)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(COPY, ignore_errors=True)

    @classmethod
    def _path(cls, rel):
        return os.path.join(COPY, rel.replace("/", os.sep))

    @classmethod
    def _copy(cls, rel):
        dst = cls._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, rel.replace("/", os.sep)), dst)
        return dst

    @classmethod
    def _read(cls, rel):
        with open(cls._path(rel), "r", encoding="utf-8", newline="") as handle:
            return handle.read()

    def _write(self, rel, text):
        dst = self._path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def _patch(self, rel, text):
        """改副本里的一份文件，用例结束时还原（故障不许漏给下一条用例）。"""
        self.addCleanup(self._write, rel, self._read(rel))
        self._write(rel, text)

    def _drop(self, rel):
        """删一份本不在副本里的文件（注入失败也不许把它漏给下一条用例）。"""
        try:
            os.remove(self._path(rel))
        except OSError:
            pass

    def _inject(self, rel, text):
        """往副本里新写一份文件，用例结束时删掉。"""
        self._write(rel, text)
        self.addCleanup(self._drop, rel)

    def _append(self, rel, line):
        self._patch(rel, self._read(rel).rstrip(NL) + NL + line + NL)

    def _remove(self, rel):
        self.addCleanup(self._copy, rel)
        os.remove(self._path(rel))

    def _victim(self):
        """挑一条豁免当计数臂的载体：它点名的文件里真的写着那句话。"""
        for path, count in self.exemptions:
            if BARE in self._read(path):
                return path, count
        raise AssertionError("not one exemption file holds a bare implementation to decrement: %s"
                             % [path for path, _count in self.exemptions])

    # ---------------------------------- 正控：真树 + 一份干净副本 ----------------------------------

    def test_the_guard_runs_on_this_tree_and_reports_what_it_scanned(self):
        """真树必须干净，而且要自报扫了什么：两个面、登记的那几条豁免、与它自己那张表对得上的条数。"""
        surface = surface_files()
        cxx_surface = cxx_surface_files()
        print("[SHA-GUARD] the one implementation: tools/hashing.py (python surface) and src/core/sha256.{h,cpp} (cxx surface)")
        print("[SHA-GUARD] the criterion: %s" % GUARD)
        print("[SHA-GUARD] the surface: %s -> %d .py file(s) under %s"
              % (", ".join(SCAN_DIRS), len(surface), ROOT))
        print("[SHA-GUARD] the surface: %s -> %d .cpp/.h file(s) under %s"
              % (CXX_DIR, len(cxx_surface), ROOT))
        for path, count in self.exemptions:
            print("[SHA-GUARD] exemption: %s (count=%d)" % (path, count))
        for path in self.allowed:
            print("[SHA-GUARD] no limit on the count: %s" % path)
        rc, out = run_guard(ROOT, "--table")
        for line in out.splitlines():
            if line.startswith("[TABLE]") or line.startswith("[OK]") or line.startswith("[RED]"):
                print("[SHA-GUARD] %s" % line)
        self.assertEqual(0, rc, "the guard is red on this very tree:%s%s" % (NL, out))
        self.assertIn("[OK]", out, out)
        #   自报的条数是前提：面没了（比如 --root 指错），这条判据就在空转。
        self.assertGreaterEqual(len(surface), SURFACE_FLOOR,
                                "the scan surface shrank to %d .py file(s): this criterion would spin on nothing"
                                % len(surface))
        for directory in SCAN_DIRS:
            self.assertTrue(any(rel.startswith(directory + "/") for rel in surface),
                            "the surface holds nothing under %s/ (the guard scans three trees)" % directory)
        self.assertGreaterEqual(len(cxx_surface), CXX_SURFACE_FLOOR,
                                "the C++ scan surface shrank to %d .cpp/.h file(s): that half of this criterion would spin on nothing"
                                % len(cxx_surface))
        self.assertTrue(any(rel.startswith(CXX_DIR + "/") for rel in cxx_surface),
                        "the C++ surface holds nothing under %s/ (the guard reads that tree)" % CXX_DIR)
        self.assertIn("cxx: %s" % CXX_DIR, out, "the guard has to report which surfaces it read:%s%s" % (NL, out))
        read = re.search("cxx read ([0-9]+) file", out)
        self.assertIsNotNone(read, "the guard does not report how many files it read on the C++ surface:%s%s" % (NL, out))
        self.assertGreaterEqual(int(read.group(1)), CXX_SURFACE_FLOOR,
                                "the guard read only %s .cpp/.h file(s) under src/: it is not seeing the C++ surface"
                                % (read.group(1) if read else "-"))
        self.assertTrue(self.exemptions, "the exemption registry came back empty (rule B/C would judge nothing)")
        #   它自报的两个数必须对得上：命中文件的条数 == 它自己那张表的行数。
        rows = [line for line in out.splitlines() if line.startswith("[TABLE] ")]
        hits = [line for line in rows if " hit(s) " in line]
        reported = int(re.search(r"holds (\d+) hits", out).group(1))
        self.assertEqual(reported, len(hits),
                         "the count the guard reports disagrees with its own table:%s%s" % (NL, out))
        #   登记表点名的每一个文件都得真的出现在那张表里（守则 B 是按它们逐条数的）。
        for path, count in self.exemptions:
            self.assertTrue(any(path in line for line in hits),
                            "%s (count=%d) is registered but missing from the table:%s%s" % (path, count, NL, out))
        for path in self.allowed:
            self.assertTrue(any(path in line for line in hits),
                            "%s is always allowed but missing from the table:%s%s" % (path, NL, out))

    def test_the_clean_copy_is_green_and_holds_exactly_the_registered_files(self):
        """副本照本仓当前的样子复制（只装它需要的那几份）：它干净，下面的红才说明是注入造成的。"""
        rc, out = run_guard(COPY)
        self.assertEqual(0, rc, "a clean copy is not clean (premise violated):%s%s" % (NL, out))
        self.assertIn("%d files hit" % len(self.files), out,
                      "the copy holds exactly the files this criterion installed (%s):%s%s"
                      % (", ".join(self.files), NL, out))

    # ---------------------------------- 反证 [A] ----------------------------------

    def test_a_second_bare_implementation_is_red_and_names_file_and_line(self):
        """副本里新写一份裸实现 ⇒ 红，并点名 文件:行。"""
        self._inject(INJECTED, NL.join(SECOND) + NL)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "a second implementation appeared in the copy and it did not turn red:%s%s"
                            % (NL, out))
        self.assertIn("[A] an unregistered raw implementation: %s:%d:" % (INJECTED, SECOND_LINE), out,
                      "if red, it has to name file:line:%s%s" % (NL, out))

    # ---------------------------------- 反证 [B]（双向） ----------------------------------

    def test_an_exemption_file_with_one_more_than_registered_is_red(self):
        """那条登记点了名的那份文件里多出一处 ⇒ 登记数与实测数不符 ⇒ 红。"""
        victim, count = self._victim()
        self._append(victim, "SECOND = " + BARE + "b" + chr(34) + "x" + chr(34) + ").hexdigest()")
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "one more implementation than registered did not turn red:%s%s" % (NL, out))
        self.assertIn("[B] an exemption entry does not match reality: %s registers count=%d, measured %d"
                      % (victim, count, count + 1), out,
                      "if red, it has to name that entry and both numbers:%s%s" % (NL, out))

    def test_an_exemption_file_with_one_fewer_than_registered_is_red(self):
        """那份文件里的一处实现换掉 ⇒ 登记比实测多 ⇒ 红（登记表陈腐同样要红）。"""
        victim, count = self._victim()
        original = self._read(victim)
        self.assertIn(BARE, original, "the victim holds nothing to decrement: %s" % victim)
        self._patch(victim, original.replace(BARE, "hashing." + "sha256_bytes(", 1))
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "one fewer implementation than registered did not turn red:%s%s" % (NL, out))
        self.assertIn("[B] an exemption entry does not match reality: %s registers count=%d, measured %d"
                      % (victim, count, count - 1), out,
                      "if red, it has to name that entry and both numbers:%s%s" % (NL, out))

    # ---------------------------------- 反证 [E]：C++ 面 ----------------------------------

    def test_a_second_hand_written_implementation_in_src_is_red_and_names_file_and_line(self):
        """副本的 src/ 下新写一份手写实现 ⇒ 红，并点名 文件:行（那一样形迹也写在红里）。"""
        self._inject(CXX_INJECTED, NL.join(CXX_SECOND) + NL)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "a second hand-written implementation appeared under src/ and it did not turn red:%s%s"
                            % (NL, out))
        self.assertIn("[E] an unregistered implementation on the C++ surface: %s:%d:" % (CXX_INJECTED, CXX_SECOND_LINE),
                      out, "if red, it has to name file:line:%s%s" % (NL, out))
        self.assertIn("the SHA-256 initial vector", out,
                      "if red, it has to name which trace it matched:%s%s" % (NL, out))

    def test_another_librarys_sha256_in_src_is_red_and_names_file_and_line(self):
        """另一份**实现来源**（另一个库的 sha256）也算一处：没登记就红，并点名 文件:行。"""
        self._inject(LIB_INJECTED, NL.join(LIB_SECOND) + NL)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "another library" + chr(39) + "s sha256 appeared under src/ and it did not turn red:%s%s" % (NL, out))
        self.assertIn("[E] an unregistered implementation on the C++ surface: %s:%d:" % (LIB_INJECTED, LIB_SECOND_LINE),
                      out, "if red, it has to name file:line:%s%s" % (NL, out))
        self.assertIn("another library" + chr(39) + "s sha256", out,
                      "if red, it has to name which trace it matched:%s%s" % (NL, out))

    def test_that_same_file_written_against_the_one_implementation_stays_green(self):
        """把同一份注入改成"喂一遍那唯一一份实现"⇒ 转绿（红 → 改回 → 转绿的那一半）。"""
        self._inject(CXX_INJECTED, NL.join(CXX_SECOND) + NL)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "the injection has to be red first, otherwise this arm proves nothing:%s%s" % (NL, out))
        self._write(CXX_INJECTED, NL.join(CXX_FIXED) + NL)
        rc, out = run_guard(COPY)
        self.assertEqual(0, rc, "it feeds the one implementation yet was judged red (false red):%s%s" % (NL, out))
        self.assertNotIn("[E]", out)

    def test_removing_the_one_cpp_implementation_is_red_and_names_it(self):
        """那份唯一实现的 .cpp 从副本里没了 ⇒ 红，并点名那份文件（那是这句话的前提）。"""
        self._remove("src/core/sha256.cpp")
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "the one implementation is gone from the copy and it did not turn red:%s%s" % (NL, out))
        self.assertIn("[C] an always-allowed file is not on the scan surface: src/core/sha256.cpp", out,
                      "if red, it has to name that file:%s%s" % (NL, out))

    # ---------------------------------- 反证 [C] ----------------------------------

    def test_an_exemption_whose_file_is_gone_is_red(self):
        """那条登记点名的文件删掉 ⇒ 红，并点名那条登记。"""
        victim = self.exemptions[-1][0]
        self._remove(victim)
        rc, out = run_guard(COPY)
        self.assertNotEqual(0, rc, "the file an exemption points at is missing and it did not turn red:%s%s"
                            % (NL, out))
        self.assertIn("[C] an exemption entry points at a file that is not on the scan surface: %s" % victim,
                      out, "if red, it has to name that entry:%s%s" % (NL, out))


if __name__ == "__main__":
    unittest.main(verbosity=2)
