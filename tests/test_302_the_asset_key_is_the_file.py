#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""票 07：资产缓存的键是身份，不是内容摘要 —— 路径 + 盘上的字节数 + 盘上那一版几时写的。

射程：产品自报的那一格（timeline_dump 报告里 asset_slots 每一行的 key：缓存**比过**的那一把键）与它自己那几格
（source_byte_count、model_name），加上盘上那份文件的字节。

一、同一份文件跑两趟，键一样：键是文件身份的函数，不是这一趟跑出来的东西。
二、盘上的文件被改写（大小不变、修改时间变了）：键跟着变，source_byte_count 不变 —— 缓存不会把上一次读到的
   字节当成这一次的。
三、同尺寸改内容（改掉模型名里的一个字符、字节数一个不差）：键跟着变，model_name 也变（产品真的读了新字节）。
四、反证（改答案里的值）：把"写的时间动过"那一份读数里的键换成**同一路径**前一份的键（一把只认路径的
   键就是这个样子），于是第二条必红并点名那把键（同样一个路径、同样一把键）。

判不了什么

- 判不了"同一个会话里第二次加进场景时不重新解析"：那要有会话的进程（控制端口那一条），而那条路的模块要进
  tests/window_ledger.py 的预算表，不在本票的边界里。同一条事实的另一半（两个实例共用一份资产、解析次数读 1）
  由 tests/test_301 判；这一条判的是"缓存凭什么认出是同一份文件"。
- 不判内容摘要：这一票不读 sha256，也不拿它当键。
- 不判墙钟：这一票一格时长也没有。
"""
import json
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _path in (HERE, os.path.join(ROOT, "tools")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import tmp_root  # noqa: E402

TMP = tmp_root.tmp_dir("t302-the-asset-key-is-the-file")
CLI = os.environ.get("MMDM_EXE") or os.path.join(ROOT, "build", "mmdm.exe")
MODEL = os.path.join("assets", "fixtures", "single-joint-pendulum.pmx")
MOTION = os.path.join("assets", "fixtures", "single-joint-pendulum.vmd")
INJECTIONS = ("MMDM_TIMELINE_TIME_BASE",)
#   模型名在 PMX 里是 UTF-16LE 的一串：换一个码元，字节数一个不差。
OTHER_FIRST_CHARACTER = u"\u3042"


def work(name):
    os.makedirs(TMP, exist_ok=True)
    path = os.path.join(TMP, name)
    if os.path.isfile(path):
        os.remove(path)
    return path


def run_cli(*argv, env=None):
    if not os.path.isfile(CLI):
        raise AssertionError("%s was not built (mise run build builds it)" % CLI)
    environment = dict(os.environ)
    for name in INJECTIONS:
        environment.pop(name, None)
    for name, value in (env or {}).items():
        environment[name] = value
    return subprocess.run([CLI, *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, env=environment)


def a_run(model_path, name, env=None):
    report = work(name + ".timeline.json")
    proc = run_cli("timeline_dump", "--model", model_path, "--motion", MOTION, "--profile", "none",
                   "--no-frame-cache", "--scrub", "0", "--output", report, env=env)
    if proc.returncode != 0:
        raise AssertionError("the dump of %r ended rc=%d, so the key this module judges was never written:"
                             "\n%s\n%s" % (model_path, proc.returncode, proc.stdout, proc.stderr))
    with open(report, encoding="utf-8") as handle:
        document = json.load(handle)
    return {"document": document, "stdout": proc.stdout, "model": model_path}


def the_key(run, where):
    slots = run["document"].get("asset_slots")
    if not isinstance(slots, list) or not slots:
        raise AssertionError("%s: the report carries no asset slot (it reads %r): the key the cache compared has"
                             " to be a cell of its own" % (where, slots))
    key = slots[0].get("key")
    if not isinstance(key, str) or not key:
        raise AssertionError("%s: the asset slot carries no key text (it reads %r)" % (where, key))
    return key


def source_bytes(run, where):
    slots = run["document"].get("asset_slots")
    if not isinstance(slots, list) or not slots:
        raise AssertionError("%s: the report carries no asset slot (it reads %r)" % (where, slots))
    value = slots[0].get("source_byte_count")
    if isinstance(value, bool) or not isinstance(value, int):
        raise AssertionError("%s: the asset slot carries no source_byte_count (it reads %r)" % (where, value))
    return value


def same_key_problems(first, second, where):
    problems = []
    if the_key(first, where + " (before)") != the_key(second, where + " (after)"):
        problems.append("%s: the key reads %r before and %r after; the file is the same one" % (where,
                        the_key(first, where), the_key(second, where)))
    return problems


def changed_key_problems(before, after, where):
    """二、三：盘上的文件变了，键就得变；字节数与名字是两个独立的见证。"""
    problems = []
    if the_key(before, where + " (before)") == the_key(after, where + " (after)"):
        problems.append("%s: the key reads %r both before and after the file on disk changed: the cache would"
                        " hand back the bytes it read the first time" % (where, the_key(after, where)))
    if source_bytes(before, where) != source_bytes(after, where):
        problems.append("%s: the file still holds %d byte(s) and the reading says %r: this arm is about another"
                        " file of the same size" % (where, source_bytes(before, where), source_bytes(after, where)))
    on_disk = os.path.getsize(os.path.join(ROOT, after["model"]))
    if source_bytes(after, where) != on_disk:
        problems.append("%s: the reading says the file holds %d byte(s), the file on disk holds %d"
                        % (where, source_bytes(after, where), on_disk))
    return problems


def a_copy(name):
    path = work(name)
    shutil.copyfile(os.path.join(ROOT, MODEL), path)
    return path


def rewrite_the_name(path, name):
    """名字换第一个字：UTF-16LE 一个码元换一个码元，字节数一个不差。"""
    if not name:
        raise AssertionError("the reading names no model, so this arm cannot change its name")
    wanted = name.encode("utf-16-le")
    other = (OTHER_FIRST_CHARACTER + name[1:]).encode("utf-16-le")
    if len(wanted) != len(other):
        raise AssertionError("this arm needs two names of one length (%d vs %d)" % (len(wanted), len(other)))
    with open(path, "rb") as handle:
        data = handle.read()
    at = data.find(wanted)
    if at < 0:
        raise AssertionError("the fixture does not carry the name %r in UTF-16LE, so this arm cannot change it"
                             % (name,))
    with open(path, "wb") as handle:
        handle.write(data[:at] + other + data[at + len(other):])
    if os.path.getsize(path) != len(data):
        raise AssertionError("the rewritten file changed size (%d -> %d): this arm is about the same size"
                             % (len(data), os.path.getsize(path)))


def move_the_written_time(path, seconds=120):
    written = os.stat(path).st_mtime
    os.utime(path, (written + seconds, written + seconds))


class TheKeyIsTheFileOnDiskTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.still = a_copy("still.pmx")
        cls.first = a_run(cls.still, "t302-still-1")
        cls.second = a_run(cls.still, "t302-still-2")

        cls.touched = a_copy("touched.pmx")
        cls.touched_before = a_run(cls.touched, "t302-touched-before")
        move_the_written_time(cls.touched)
        cls.touched_after = a_run(cls.touched, "t302-touched-after")

        cls.rewritten = a_copy("rewritten.pmx")
        cls.rewritten_before = a_run(cls.rewritten, "t302-rewritten-before")
        rewrite_the_name(cls.rewritten, cls.rewritten_before["document"].get("model_name"))
        move_the_written_time(cls.rewritten)
        cls.rewritten_after = a_run(cls.rewritten, "t302-rewritten-after")

    def test_the_same_file_read_twice_is_the_same_key(self):
        problems = same_key_problems(self.first, self.second, "one file, two runs")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T302] A: key=%r" % the_key(self.first, "one file"))

    def test_a_file_written_again_is_another_key(self):
        problems = changed_key_problems(self.touched_before, self.touched_after, "a file whose written time moved")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T302] B: %r -> %r" % (the_key(self.touched_before, "before"),
                                      the_key(self.touched_after, "after")))

    def test_other_bytes_of_the_same_size_are_another_key(self):
        problems = changed_key_problems(self.rewritten_before, self.rewritten_after,
                                        "a file rewritten with the same size")
        before_name = self.rewritten_before["document"].get("model_name")
        after_name = self.rewritten_after["document"].get("model_name")
        if before_name == after_name:
            problems.append("a file rewritten with the same size but another name reads the name %r before and"
                            " after: the product did not read the new bytes" % (after_name,))
        if source_bytes(self.rewritten_before, "before") != os.path.getsize(os.path.join(ROOT, self.rewritten)):
            problems.append("the rewritten file is not the sizes this arm needs")
        self.assertEqual(problems, [], "\n".join(problems))
        print("[T302] C: %r -> %r (%r -> %r)" % (the_key(self.rewritten_before, "before"),
                                                  the_key(self.rewritten_after, "after"), before_name, after_name))


class TheKeyThatIgnoresTheFileIsRedTest(unittest.TestCase):
    """四：把"写的时间动过"那一份的键换成同一路径前一份的键 —— 第二条必红并点名那把键。"""

    @classmethod
    def setUpClass(cls):
        cls.touched = a_copy("doctored-touched.pmx")
        cls.touched_before = a_run(cls.touched, "t302-doctored-touched-before")
        move_the_written_time(cls.touched)
        cls.touched_after = a_run(cls.touched, "t302-doctored-touched-after")
        cls.doctored = json.loads(json.dumps(cls.touched_after))
        the_key(cls.touched_before, "the reading the doctored key comes from")
        cls.doctored["document"]["asset_slots"][0]["key"] = the_key(cls.touched_before, "the earlier reading")

    def test_a_key_that_only_knows_the_path_is_red(self):
        self.assertEqual(changed_key_problems(self.touched_before, self.touched_after, "the same file, written"
                                                                                      " again"), [],
                         "the control arm is not green: the counter-proof would spin on nothing")
        red = changed_key_problems(self.touched_before, self.doctored, "a key that only knows the path")
        self.assertTrue(red, "the same path with another written time reports the same key and the criterion is"
                             " still judged as telling two files apart")
        self.assertIn("key reads", " ".join(red))
        print("[T302] D: %s" % red[0][:200])

    def test_the_doctored_reading_moves_one_cell(self):
        before = self.touched_before["document"]["asset_slots"][0]
        after = self.doctored["document"]["asset_slots"][0]
        self.assertEqual(sorted(before), sorted(after), "the two readings do not even carry the same cells")
        for cell in sorted(before):
            if cell == "key":
                continue
            self.assertEqual(before[cell], after[cell],
                             "the doctored reading moved %r (%r -> %r): only the key is changed"
                             % (cell, before[cell], after[cell]))
        print("[T302] E: the doctored key reads %r" % (after["key"],))


if __name__ == "__main__":
    unittest.main(verbosity=2)
