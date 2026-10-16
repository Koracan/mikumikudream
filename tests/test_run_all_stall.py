#!/usr/bin/env python3
# SELF-TEST-MODULE: tests/run_all.py -- the stall detector, the one anti-hang bound left
"""停滞检测：整跑里**唯一**那道防卡死的界。

它判的是「整跑有没有在推进」（有没有**新块启动**），不是「这一块花了多久」：计时器只有一个，
**任何一次新块启动都把它清零**；没有任何新块启动已经满 360 s ⇒ 杀掉**当时所有还在运行的块**，
那些块整块记未判定，判词点名「没有任何新块启动」那件事与那个数。

**缝**有两条：
  * **规则**在进程内钉住，而且判据自己给一个钟（StallWatch 的 clock 口子）—— 于是这条判据不取真
    时间、不真等 360 s，也不受这台机器忙不忙影响：喂进去的「时间」是判据自己走的。
  * **接线**由假仓库 + 真 runner 钉住：一条**故意卡死**的假模块（阻塞在一个没有对端的读上）会被
    收走、整块记未判定并点名停滞。那两条在 tests/test_run_all_parallel.py 与
    tests/test_run_all_blocks.py 里（真进程、真杀）；这里放的是它的**控制组**：界被口子放大之后，
    一次普通的分块跑（16 块 / -j 4）照旧绿、没有 [UNKNOWN]、判词里没有那句停滞。

正控：上面那条普通跑绿的臂；头部那一格说的是**生效值**以及它从哪来（与 perf-target 同族的形状）。

这条判据为什么不真等 360 s：那个数有环境覆盖口子（$MMDM_TEST_STALL_TIMEOUT，与
$MMDM_TEST_PERF_TARGET 同族：一个具名常量 + 覆盖口子 + 生效值回显在结果文件头）。

**为什么「块不断启动」那一半没有在真进程上做**（写下来免得下一个人再试一遍）：让真跑的两次块启动
之间的间隔小于界、而整跑又比界长，靠的是「块数 / 并发度 × 一块的耗时」—— 也就是这台机器有多快。
要有辨别力就得把界压到接近「一块的耗时」，那时任何负载抖动都会让**一条控制组判据**假红；要让界
不受负载影响，它就得远大于「一块的耗时」，那样整跑又超不过界、这条臂变成一句空话。所以这一半由
上面那条**不取真时钟**的规则反证收：喂进去的新块启动一直不断，而假时间早已走过界的好几倍。
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_all            # noqa: E402
import run_all_harness as harness  # noqa: E402


class FakeClock(object):
    """判据自己给的钟：它不取真时间，走不走由喂它的人说。"""

    def __init__(self, now=0.0):
        self.now = float(now)

    def __call__(self):
        return self.now


class FakeProcess(object):
    """一个块的进程（只记自己被刀砍了几次）。"""

    def __init__(self):
        self.killed = 0

    def kill(self):
        self.killed += 1


class TheBoundIsOneTimerTest(unittest.TestCase):
    """规则：**复位条件只有「一个新块启动」**；到界时杀掉的是「当时所有还在运行的块」。"""

    def test_the_timer_resets_only_when_a_new_block_starts(self):
        clock = FakeClock()
        watch = run_all.StallWatch(360.0, clock=clock, poll=0.01)
        handed_back = FakeProcess()
        watch.block_started(0, handed_back)
        watch.block_finished(0)          # 它已经交账：从此不在「还在运行的块」里
        live = []
        for index in range(1, 11):
            clock.now += 300.0           # 每一步都还没到界：新块启动把计时器清零
            self.assertIsNone(watch.overdue(),
                              "a new block started 300s ago (the limit is 360s): nothing may be killed")
            live.append(FakeProcess())
            watch.block_started(index, live[-1])
        clock.now = 3359.0               # 离最后一次新块启动 359 s：还差一点
        self.assertIsNone(watch.overdue(), "just under the limit: nothing may be killed yet")
        clock.now = 3360.0               # 满 360 s
        note = watch.overdue()
        self.assertIsNotNone(note, "no new block has started for 360.0s: the one bound has to fire")
        self.assertIn("no new block has started for 360.0s", note)
        self.assertIn("the limit is 360s", note)
        self.assertIn(run_all.STALL_TIMEOUT_ENV, note)
        self.assertEqual(handed_back.killed, 0,
                         "the block that already handed its account back was not running any more")
        self.assertEqual([process.killed for process in live], [1] * len(live),
                         "every block that was still running is killed exactly once")
        self.assertEqual(watch.take_note(7), note, "each killed block is handed that note")
        self.assertIsNone(watch.take_note(7), "and it is handed back only once")
        #   到界之后又有新块启动 ⇒ 计时器跟着清零（这道界不是「一次就锁死」）；没有块在跑时不判。
        clock.now = 5000.0
        self.assertIsNone(watch.overdue(), "no live block left: there is nothing to judge")
        watch.block_started(99, FakeProcess())
        self.assertIsNone(watch.overdue(), "a new block just started: the timer is reset")

    def test_the_bound_is_a_flat_constant_with_an_override_knob(self):
        """那个数是**扁平常量**（360 s：理由与实测锚写在 run_all_collect 里）＋一个覆盖口子。

        写坏的值当作没给：口子坏掉不许把整跑带崩，也绝不许让它悄悄变成「永不触发」。
        """
        self.assertEqual(run_all.stall_timeout(), 360.0, "the flat constant")
        self.assertEqual(run_all.stall_timeout_text(), "360s", "not overridden: the value as it is")
        os.environ[run_all.STALL_TIMEOUT_ENV] = "2.5"
        try:
            self.assertEqual(run_all.stall_timeout(), 2.5)
            self.assertIn("2.5s", run_all.stall_timeout_text())
            self.assertIn("overridden by $%s" % run_all.STALL_TIMEOUT_ENV, run_all.stall_timeout_text())
        finally:
            del os.environ[run_all.STALL_TIMEOUT_ENV]
        self.assertEqual(run_all.stall_timeout(), 360.0, "and it goes back to the constant")
        for rotten in ("", "0", "-3", "many"):
            os.environ[run_all.STALL_TIMEOUT_ENV] = rotten
            try:
                self.assertEqual(run_all.stall_timeout(), 360.0,
                                 "%r is not a usable bound: it has to fall back to the constant" % rotten)
            finally:
                del os.environ[run_all.STALL_TIMEOUT_ENV]


class AnOrdinarySplitRunIsGreenTest(unittest.TestCase):
    """控制组：界被口子放大之后，一次普通的分块跑照旧绿 —— 这道界不误伤正常的跑。"""

    def test_a_normal_split_run_never_trips_it(self):
        blocks = tuple(("b%02d" % index, "product paths disjoint, no shared mutable state", index)
                       for index in range(16))
        repo = harness.make_repo("stall-quiet", {
            "test_aaa_many.py": harness.blocked_module(blocks=blocks, cases=16)})
        proc = harness.run(repo, "-j", "4", env={run_all.STALL_TIMEOUT_ENV: "8"})
        blob = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 0, blob)
        body = harness.result_body(proc)
        self.assertEqual(len([line for line in body.splitlines() if line.startswith("[BLOCK] ")]), 16,
                         "the fixture really is a 16-block run: %s" % body)
        self.assertNotIn("no new block has started", blob)
        self.assertNotIn("[UNKNOWN]", body)
        self.assertEqual(harness.account(body)["problems"], [])
        self.assertIn("passed 16", harness.result_line(proc), harness.result_line(proc))
        #   头部那一格说的是**生效值**以及它从哪来（与 perf-target 同族的形状）。
        self.assertIn("stall-timeout = 8s (overridden by $%s)" % run_all.STALL_TIMEOUT_ENV, body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
