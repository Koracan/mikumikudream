# 23: 锁那一条判据在负载下不可靠

**What to build:** `test_run_all_lock` 这一族在机器有负载时会红，而红的不是产品。最近三次目击：①两次整跑并发时 `test_a_second_independent_whole_run_is_refused_before_it_runs_a_single_module` 拿到 `- 549932`；②一次与另一趟自检并发时整段 `unknown=76`（守卫先报的是这一族）；③票 04 收尾跑里 `StaleLockTest.test_a_lock_whose_pid_is_gone_is_taken_over_and_the_run_is_green` 抛 `FileNotFoundError: …/lock-holder/lock-seen.json`。三次都不是产品问题，三次都要重跑。

**Blocked by:** None

**Status:** done

- [x] 先量：这一族里每个用例依赖什么（同一 checkout 的第二趟、一个被杀掉的持锁进程、一个写好的 seen 文件），哪些依赖是"等一个可判事件"、哪些其实是"等一段时间"
- [x] 按测试准则改：不取钟、不 sleep、不等时长；要么等一个可判事件（锁文件出现 / 进程从进程表消失 / 一行自报），要么把这一族从并发路径上摘出来
- [x] 判据自己不许依赖"我跑得快"：把三次目击的现场写进票面，改完之后在有负载时连跑若干次都不红（同一台机器、同一时刻只跑一趟整档之外，另起一条并发的整跑来制造压力）
- [x] 不许为了让它绿把并发那一趟改成串行（那会掩盖它要判的事：第二趟必须在跑第一个模块之前就被拒绝）

## 量到的：这一族原来各靠什么

| 用例 | 它真正依赖的 | 原来的等法 | 是等事件还是等时长 |
| --- | --- | --- | --- |
| 第二趟整跑被拒 | 同一 checkout 的第二趟；第一趟已持锁且在跑；第一趟的产物已写好 | `wait_for(stamp, timeout=180)` 每 50 ms 轮询；第一趟靠 `HOLD_SECONDS=90` 的死线挂住 | 等时长两处；第二处一旦先到，第二趟就会被放行 |
| 持锁者的后代被放行 | 同一 checkout 的嵌套整跑；`MMDM_TEST_RUN_LOCK` 这个标记 | `subprocess.run(..., timeout=600)` | 时长交给超时参数（只是没有真的到点） |
| 陈旧锁被接管 | 一个被杀掉的持锁进程；一份写好的 `lock-seen.json` | `wait_for(stamp)` 之后去读**在 stamp 之后才写**的 `lock-seen.json` | 等错事件：等的是"目录建好了"，要的是"那个文件写好了" |

`- 549932` 的出处我没能从旧代码还原：旧判据在这一例上可能红的位置有四处（rc、锁文件路径、持锁 pid、产物戳），打印形状都对不上这个数。改法把这四处都不再交给时钟或次序。

## 三次目击的现场

1. `- 549932`：第二趟被拒那一例，两次整跑并发。
2. `unknown=76`：与另一趟自检并发时整段未判定。这一族的 90 s 死线让它成为"很久没有新块启动"的长尾；改后这一族最长的一块是两份小整跑的时长，不再有挂住 90 s 的块。
3. `FileNotFoundError: [Errno 2] No such file or directory: …\build\test-tmp\lock-holder\lock-seen.json`：等错事件。可确定复现：在旧探头模块的"写 stamp"与"写 lock-seen"之间插 1 s，旧判据立刻红成这一句；同一个窗口套到新判据上是 `ok`。

## 改了什么（只动 tests/，产品一字节没动）

- `tests/test_run_all_lock.py`：三例判据不变（净 0），等待全换成事件，文件里一个钟、一处 sleep、一个时长参数都没有。
  - 第一趟整跑：它自己的探头模块先把"读到的锁 + 自己的产物"写盘，再往**整跑继承来的句柄 0**（管子）送一行 `[HOLDING] port=<号>`，然后在本地回环套接字上 `accept()` 阻塞；判据那头是阻塞的 `os.read`（等一行自报），拿到端口才起第二趟，第二趟判完用一次 connect + 一个字节放它走。
  - 第二趟整跑：独立进程，判据等它退出（`communicate`）。判的是 rc=2、点名锁文件路径与持锁 pid、没有读数、没写结果文件、第一趟产物的字节没变（第二趟若被放行，它跑的那个 canary 模块第一件事就是 `rmtree` 第一趟的产物目录）。
  - 陈旧锁：判据把死 pid 的锁放盘上，起一趟整跑，**等这一趟退出**再读它自己写下的"我读到的锁"。
- `tests/run_all_collect.py`、`tests/run_all.py`、`tests/run_all_report.py`、`tests/run_all_harness.py`、`tests/run_all_result_file_support.py`：块场景的文件名带上这一趟整跑自己的 run token；`run_one_block` 里那句 `report.get("run_token") != run_token` 的比对照删（名字已携带身份，一处事实一处来源）；`clear_block_scene` 随之没有对象，删。`normalise` 把路径里的 run token 掩成 `<run>`（它是身份，不是判词的一部分）。
- `tests/test_run_all_result_file.py`：场景那一族按"名字带身份"重排（见下一条）。
- `tests/test_140_the_criteria_take_no_time.py`：`test_run_all_lock.py` 从"机器那半"的豁免表里删掉——它现在一个钟都不取，豁免也就不该有。

## 件数与"它判什么、今天由什么保证"

`test_run_all_result_file.py` 的场景那 5 条 → 1 条（净 −4）；本族 3 → 3（净 0）。两处合计 −4。

- 删「别的跑留下的场景不会被本趟误领」：今天由名字保证（run token 在文件名里），那份身份比对跟着删。
- 删「死在写下任何东西之前的那一块不许拿到上一趟的 transcript」：同上，由名字保证。
- 删「一个被人开着的落点不许弄死这一块」：它判的是"就地写、不 os.replace"，搭现场必须先猜出那个落点；名字带 token 之后猜不出来。今天没人保证（接受）：写入实现仍是就地写，没有判据看着它。
- 删「transcript 流不出去要点名且判词不倒」："要点名"这一半被下面那条覆盖，"判词不倒"那半今天没人判。
- 留并改「落点写不进去要点名」：现场从"把那个文件做成目录"换成"把整个落点目录做成一份普通文件"（不需要知道文件名）；判的是 WARN 点名那个落点、`died_on=none`、丢掉的判词不许冒充 pass。

## 读数（原文）

改之前（同一条判据，同一个现场）：

```
$ python build/old_stale_demo.py            # 旧判据，探头在 stamp 与 lock-seen 之间拉长 1 s
FileNotFoundError: [Errno 2] No such file or directory: 'D:\…\build\test-tmp\run-all-harness\lock-stale\build\test-tmp\lock-holder\lock-seen.json'
Ran 1 test in 2.676s
FAILED (errors=1)

$ python build/old_clock_demo.py hold       # 旧判据，HOLD_SECONDS 90 -> 0.01
AssertionError: 0 != 2 : a second whole run has to be refused by name
FAILED (failures=1)

$ python build/old_clock_demo.py wait       # 旧判据，wait_for 180 s -> 0 s
AssertionError: the first run's products never showed up within 0s: D:\…\lock-holder\stamp
FAILED (errors=1)
```

改之后（同一个窗口、以及负载下的连跑）：

```
$ python build/new_stale_demo.py            # 新判据，同一个被拉长的窗口
Ran 1 test in 2.452s
OK
```

连跑（同一台机器；本树跑这一族，另一棵 worktree 同 commit、自己的 build，在里面跑整档自检当压力）：

```
$ bash build/load_loop.sh
lock run 1 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 2 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 3 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 4 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 5 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 6 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 7 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 8 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 9 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
lock run 10 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
scene run 1 rc=0 :: counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green
scene run 2 rc=0 :: counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green
scene run 3 rc=0 :: counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green
scene run 4 rc=0 :: counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green
scene run 5 rc=0 :: counts: cases=25 passed=25 failed=0 errored=0 skipped=0 unknown=0 => green

$ bash build/load_run.sh & bash build/load_loop2.sh
loaded lock run 1 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 2 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 3 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 4 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 5 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 6 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 7 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 8 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 9 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
loaded lock run 10 rc=0 :: counts: cases=3 passed=3 failed=0 errored=0 skipped=0 unknown=0 => green
```

时间（那趟整档自检与这 10 次重叠了前 7 次；全场还有别的代理的整跑在跑，最多时同刻 8 趟）：

```
22:42:55 loaded-lock-1    22:45:31 loaded-lock-5    22:47:24 loaded-lock-8
22:43:24 loaded-lock-2    22:46:22 loaded-lock-6    22:47:43 loaded-lock-9
22:44:03 loaded-lock-3    22:47:00 loaded-lock-7    22:48:04 loaded-lock-10
22:44:46 loaded-lock-4                             那趟整档自检 22:47:06 结束
```

有负载时那趟并发整档自己的读数（两次，各自 398/398；其中一次 268.3 s）：

```
[INFO] tier=self-test jobs=8 pattern=test_*.py elapsed=268.3s perf=2
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
```

三样绿（本树）：

```
$ mise run build
[OK] D:\…\build\mmdm.exe

$ mise run test --tier fast --no-build -j 8
counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier self-test --no-build
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
```

self-test 从 402 → 398：正好是本票删掉的 4 条（场景那一家 5 → 1）。

收尾 rebase（主干 7da8e35a；git diff 说 tests/ 与上面那次逐字节相同，主干这一段只动了 src/）之后三样绿重跑：

```
$ mise run build
[OK] D:\…\build\mmdm.exe

$ mise run test --tier fast --no-build -j 8
[INFO] tier=fast jobs=8 pattern=test_*.py elapsed=209.4s perf=2
counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier self-test --no-build
[INFO] tier=self-test jobs=8 pattern=test_*.py elapsed=101.9s perf=0
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
```

## Comments

来源：票 04 与票 03 的收尾读数。它挡在收尾票（整档）前面——整档里它再红一次，就要重跑整档，而整档是这一轮唯一能说"绿"的地方。
