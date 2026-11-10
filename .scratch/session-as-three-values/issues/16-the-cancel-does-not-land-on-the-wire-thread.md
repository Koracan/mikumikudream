# 16: 取消不落在 wire 线程上

**What to build:** 宿主线程正跑一个长算子时，从控制口来的一次杀请求不许把界面回调带到那条线程上。选一条：把取消排队交给宿主线程，或等算子层给一个按名调用、线程安全的取消门。

**Blocked by:** 07

**Status:** done

- [x] 先证明洞存在：宿主线程忙时打线程号，看回调落在哪条线程
- [x] 判据：宿主线程忙时杀请求仍能让那次调用收场，且界面回调只出现在宿主线程
- [x] 不许为了这条在调用口上加一把全局锁（说明为什么不）

## Comments

选了第一条：把取消排队交给宿主线程。选它的理由：线上那一条线程手上的答案簿（`clients`、`finished`）本来就只属于它自己，答案只写得出在那条线程上；能搬走的只有"进口"这一半。第二条（算子层给一个按名调用、线程安全的取消门）要动 `SessionLender` / `WritingContext` 那一套，那是 07 的正身，不碰。

### 洞（改之前，同一支器械的原文读数）

```
INSTRUMENT version=1 lines=5 cells=2
WIREHOST thread=321820 cells=1
WIRECALL name=cancel_export thread=323720 depth=2 cells=3
WIRESCOPE thread=321820 cells=1
WIRESCOPE thread=321820 cells=1
WIRESCOPE thread=321820 cells=1
```

宿主这一条线程是 321820，那一次取消的进口在 323720（端口那一条线程），深度 2 —— 它套在宿主那一段脚本作用域里，两层作用域同时在改口的 `depth_` / `surfaces_`。界面那一侧的跟上（`note_the_call` / `note_the_scope_closed`）就挂在这一次进口上，于是它落到了端口那条线程上。

### 改了什么（只动控制口这一侧）

- `src/control/control_port_internal.h`：`Impl` 多一格 `a_cancel_is_owed`（取消欠宿主一拍）。
- `src/control/control_port_dispatch.cpp`：kill 在端口那一条线程上只做两件事——打断正在跑的那一条、把队里的点名拒掉，再记下"取消欠宿主一拍"；它不再进口，也不再向会话借借条。
- `src/control/control_port.cpp`：`drain_once()` 在推请求之前先取这一笔欠账（`cancel_once()`），那就是 `cancel_export` 的一次按名调用，借条、落地点与监听者都在宿主这一条线程上；`busy`（这一条线程正在跑一段脚本）时它照旧让路。
- 答案的措辞跟着改：原句"a cancellable long task was asked to cancel itself"换成"the cancel of a cancellable long task is owed to the host thread's next turn"——这一条线程此刻只知道欠账，不知道那次取消的下场。
- `docs/adr/0018-control-port.md`：kill 那一段多两件事（不进口、取消欠宿主一拍）。

不加大锁的理由：加在调用口上的锁要给每一次调用付钱（界面每拍十几条读数、脚本里每条都算），而它换不来这件事——回调仍然从端口那条线程进来，只是排着队进来；这条判据要的是"回调只出现在宿主线程"，锁给不了，只有把这一次进口整个搬走才给得了。端口自己那把 `mutex` 只在两处各锁一下就放（一次读写那一格欠账），从不跨着一次调用拿。

### 判据

新的 `tests/test_430_the_cancel_never_enters_the_door_on_the_wire.py`（1 条用例）+ 器械 `tests/test_430_the_cancel_never_enters_the_door_on_the_wire.cpp`（自报 `WIREHOST` / `WIRECALL` / `WIRESCOPE` 三行，行形住 `tests/instrument_self_report.py`）：器械自己就是一台宿主，拿产品自己的控制端口、会话与算子调用口，自己在主线程上转宿主的队列；判据从线上发一段死循环（它先在 `--dir` 里落 `held` 再转），看到标记就发 kill，两条答案到手之后写 `done`。判的是：那次调用收场（答案说 kill 打断的、打断之前写下的 result / stdout 还在）、端口事后照旧服务、一次普通的脚本崩溃与 kill 读起来是两件事，以及取消与每一次作用域收尾都落在 `WIREHOST` 那条线程上。

改之后同一支器械（同一个现场）：

```
INSTRUMENT version=1 lines=6 cells=2
WIREHOST thread=322588 cells=1
WIRESCOPE thread=322588 cells=1
WIRECALL name=cancel_export thread=322588 depth=1 cells=3
WIRESCOPE thread=322588 cells=1
WIRESCOPE thread=322588 cells=1
WIRESCOPE thread=322588 cells=1
```

反证两路：①外面伪造读数——把取消那一行的线程号改掉、把那一行拿掉、把某一次收尾的线程号改掉、把 `WIREHOST` 拿掉，同一个判决函数各自叫出来（写在同一条用例里，为了不多一件；把每一条行的号一起挪 1 则不许叫）。②真红：改之前那一版产品上这条判据红成

```
the kill's cancel reached the door on thread 323720 at depth 2, and the host turns its queue on thread 321820: the wire thread brought the door's callbacks (and with them the window's catch-up) onto a thread that is not the host's
```

再把 `cancel_once()` 那一次取欠账拿掉（产品里一处，只为反证，反证完改回）：`test_430` 红，`test_139` 的 kill 那一条红成 `the kill left the export flying: … 'cancelled': False, 'frame_last': 7192, 'frame_total': 7192`（83 MB 产物也装上了）。

### 件数

本票净 0：`test_430` +1 条；`test_383` 的 `test_a_kill_answers_through_a_dead_loop_and_that_run_says_it_was_killed` 删掉 −1 条。删掉那一条判的是：宿主线程卡在一段死循环里时 kill 仍答得出来、那次跑被打断并保住打断之前写下的 result / stdout / stderr、端口事后照旧服务、脚本自己的崩溃与 kill 是两件事。今天由两处保证：本票新判据用同一台器械宿主判同样这几件事（`settled_problems` / `after_the_kill_problems`），而真产品那条路（`mmdm.exe --session host`）由 `test_99_mcp_kill` 的真宿主一族与 `test_133/135/136` 保证。`test_139` 的件数不变（5）。

### 三样绿（本树，收尾 rebase 之后：main `b2d1d817`；读数取自功能提交 `91e403c4` 之上的树，dirty=no，之后只多一条票面提交）

```
$ mise run build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v16\build\mmdm.exe

$ mise run test --tier fast --no-build -j 3
#20261110T190518Z-fast-j3 fast … @a08f14c3 (dirty=no, branch=mig/v16, exe-sha256=b15336f5995837ef …)
counts: cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier self-test --no-build
#20261110T190751Z-self-test-j8 self-test … @a08f14c3 (dirty=no, branch=mig/v16, exe-sha256=b15336f5995837ef …)
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
```

rebase 之前同一份改动（`2423af0f`）也是这两组数：fast 1489/1489（447.4 s）、self-test 398/398（180.3 s）。

### 最可能被推翻的一个决定

`test_139` 的 kill 那一条原来靠"产品自己的取消把那个 park 放出来"：宿主那条线程正卡在 `export_progress` 这条读数的里面（`$MMDM_EXPORT_HOLD` 那条缝按住的正是它），旧实现能从端口那条线程把取消拍进去，park 就醒来。改成"取消欠宿主一拍"以后，宿主那条线程正卡着，没人来取这一拍——那一条会挂死（实测：40 s 不回来；整档里表现为 360 s 停滞、整块记未判定）。这一票的选择是让判据在 kill 之后自己写 `go` 把那条线程放出来，产品的取消仍然被判（`cancelled` 为真、取消落在整段范围之前、没有产物；把 `cancel_once()` 拿掉这条就红，见上）。

被推翻的那一半是"宿主线程正卡在一条不合作的算子里的那一次调用也能被 kill 收场"：这一条今天做不到，也没人判。要它，就得走票面的第二条路——算子层一个按名调用、线程安全的取消门（`SessionLender` / `WritingContext` 那一套，07 的正身）。

### 做不到的明写

- 宿主线程卡在一条不合作的 C++ 算子里的那一次调用，这一版收不了场：取消欠宿主一拍，而它正卡在那儿取不了。今天没有判据判它（`test_430` 的 docstring 里写着这一条判不了什么）。
- "端口那一条线程永远不进口"是靠这一次的搬动，不是靠类型：`Impl` 手上还拿着借条源（跑一段脚本要用它，而那是宿主线程上的事），所以将来谁在端口那条线程上写一次 `call` 仍然编得过。要把它变成结构，得把借条源只交给宿主那一侧的取队列路径——那是 07 把借条机器拆掉时顺手的事。
