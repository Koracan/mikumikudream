# 16: 取消不落在 wire 线程上

**What to build:** 宿主线程正跑一个长算子时，从控制口来的一次杀请求不许把界面回调带到那条线程上。选一条：把取消排队交给宿主线程，或等算子层给一个按名调用、线程安全的取消门。

**Blocked by:** 07

**Status:** done

- [x] 先证明洞存在：宿主线程忙时打线程号，看回调落在哪条线程
- [x] 判据：宿主线程忙时杀请求仍能让那次调用收场，且界面回调只出现在宿主线程
- [x] 不许为了这条在调用口上加一把全局锁（说明为什么不）

## Comments

一次 kill 是两件事，只有第二件能搬：**取消要到达正在跑的那一段**（它收不了场就没人收得了），**答案与回调只许从宿主线程出来**。第一件留在端口那一条线程上（它是唯一知道 kill 来了的那一条），做法是设一格"请它停"的旗子——不进口、不调答案、不借借条；第二件欠宿主一拍，宿主下一次取队列时先取它。

被推翻过的切法（记在这里，因为它是这一条最容易走错的地方）：先只把"取消"整个搬给宿主（端口那一条线程只记一笔欠账）。那样一来宿主正卡在一条长算子里面时没人来取这一拍，`test_139` 那一条（"产品自己的取消把飞行停住"）会挂死，`test_383` 那一条（"it answered is itself the reading that kill did not queue behind the thing it was asked to stop"）要判的东西也不存在了。这两条是这件的正控，不是旧形状。

### 洞（改之前，同一支器械的原文读数）

```
INSTRUMENT version=1 lines=7 cells=2
WIREHOST thread=345468 cells=1
WIRELONG stop_asked=0 cells=1
WIRECALL name=cancel_export thread=321596 depth=3 cells=3
WIRECALL name=wire_probe_long thread=345468 depth=2 cells=3
WIRESCOPE thread=345468 cells=1
WIRESCOPE thread=345468 cells=1
WIRESCOPE thread=345468 cells=1
```

两件事一起红：那一条长算子`stop_asked=0`（kill 没到正在跑的那一段，是判据自己把它放出来的），而取消的进口在 321596 —— 端口那一条线程 —— 深度 3（套在宿主那一段脚本作用域与那一条长算子里面）。判据红成

```
the kill's cancel reached the door on thread 321596 at depth 3, and the host turns its queue on thread 345468: the wire thread brought the door's callbacks (and with them the window's catch-up) onto a thread that is not the host's
the long call a kill was asked to stop was never asked to stop (its own line says stop_asked=0): the kill did not reach the call that was running
```

### 改了什么

- `src/core/stop_request.h` / `src/core/stop_request.cpp`：一格原子"有人请正在跑的那一段停下来"，三个入口——端口那一条线程提、正在跑那一段自己读、下一个请求开跑前清。它是进程级的事实（解释器那条中断是同一件事的另一半，读它的是 CPython），于是住在内核层，端口与会话都够得到它，谁也不必多一条通往会话的路。
- `src/control/control_port_dispatch.cpp`：kill 在端口那一条线程上做三件事——提这一格、打断解释器（只能由它发）、清队并各自点名拒掉；再记下"取消欠宿主一拍"。它不进口。
- `src/control/control_port.cpp`：`drain_once()` 在推请求之前先取那一笔欠账（`cancel_once()`），那就是 `cancel_export` 的一次按名调用——借条、落地点、监听者、窗口都在宿主这一条线程上。`busy` 时让路。
- `src/session/app_export.cpp`：`$MMDM_EXPORT_HOLD` 那条缝的等待也读这一格（它就是"等一个可判事件的那一处"）。
- 答案的措辞：原句"a cancellable long task was asked to cancel itself"换成"the cancel of a cancellable long task is owed to the host thread's next turn"——端口那一条线程此刻只知道欠账，不知道那次按名调用的下场。
- `docs/adr/0018-control-port.md`：kill 那一段改成三件事，并写明"要停下一段长活靠的是那一格标志，不是那次按名调用"。

没在调用口加锁：锁要给每一次调用付钱（界面每拍十几条读数、脚本里每条都算），而它换不来这件事——回调仍然从端口那条线程进来，只是排着队进来；要"回调只出现在宿主线程"，只有把这一次进口整个搬走。端口自己那把 `mutex` 只在读写那一格欠账时各锁一下就放。

端口那条线程上不进口，是可查的：

```
$ grep -n 'OperatorDoor::instance().call\|borrow_writing_context' src/control/control_port_wire.cpp src/control/control_port_dispatch.cpp src/control/control_port_envelope.cpp
(no match: no door call, no ticket, on the wire path)

$ grep -n 'cancel_once\|OperatorDoor::instance().call\|ask_the_running_call_to_stop\|forget_the_stop_request\|interrupt_running_script' src/control/*.cpp src/session/app_export.cpp
src/control/control_port.cpp:59:void ControlPort::Impl::cancel_once() {
src/control/control_port.cpp:73:    mmdm::OperatorDoor::instance().call("cancel_export", no_params, ignored,
src/control/control_port.cpp:84:    cancel_once();
src/control/control_port_dispatch.cpp:60:        mmdm::ask_the_running_call_to_stop();
src/control/control_port_dispatch.cpp:68:            mmdm::interrupt_running_script();
src/control/control_port_dispatch.cpp:176:    mmdm::forget_the_stop_request();
```

只有一处 `call(`，在 `cancel_once()` 里；而 `cancel_once()` 只被 `drain_once()` 调一次（宿主那一拍）。

### 改之后（同一支器械）的读数

```
INSTRUMENT version=1 lines=8 cells=2
WIREHOST thread=346252 cells=1
WIRELONG stop_asked=1 cells=1
WIRECALL name=wire_probe_long thread=346252 depth=2 cells=3
WIRESCOPE thread=346252 cells=1
WIRECALL name=cancel_export thread=346252 depth=1 cells=3
WIRESCOPE thread=346252 cells=1
WIRESCOPE thread=346252 cells=1
WIRESCOPE thread=346252 cells=1
```

那一条长算子`stop_asked=1`（kill 到了正在跑的那一段，它自己收场），取消在宿主那一条线程上、深度 1（没有和宿主那一段作用域套在一起）。

### 判据

`tests/test_430_the_cancel_never_enters_the_door_on_the_wire.py`（1 条）+ 器械 `tests/test_430_the_cancel_never_enters_the_door_on_the_wire.cpp`（自报 `WIREHOST` / `WIRECALL` / `WIRESCOPE` / `WIRELONG` 四行，行形住 `tests/instrument_self_report.py`）。器械自己就是一台宿主，自己装一条长算子：那条算子先落 `held`，然后停在"请停"那一格上——这就是"宿主那条线程正卡在一条长算子里面"。判据从线上发一段脚本（调那条算子，然后转到被打断为止），看到 `held` 就发 kill，然后判：取消到了正在跑的那一段（`stop_asked=1`）、那一跑因此收场（error + kill/interrupt + 打断的 traceback）、端口事后照旧服务（普通请求与服务端自己抛的异常两条）、以及取消与每一次作用域收尾都落在 `WIREHOST` 那条线程上。

反证：①把读数改坏——取消那一行的号、拿掉那一行、某一次收尾的号、拿掉 `WIREHOST`、把 `stop_asked` 改成 0、拿掉 `WIRELONG` 那一行，同一个判决函数各自叫出来；每行的号一起挪 1 则不许叫。②真红：把端口那一侧退回改之前（`src/control` 与 `src/session/app_export.cpp` 取 `b2d1d817` 那一版），判据红成上面那两条，并且它得自己写 `go` 才收得住（25.9 s 里那一次调用一直没回来）。

`test_383` 与 `test_139` 原样（`git diff b2d1d817 -- tests/test_139* tests/test_383*` 为空），两条都绿——它们判的正是这一件功能的正控。

### 件数

本票净 +1：`test_430` 一条新判据；两条判据（`test_383` 的 kill 那一条、`test_139` 的 kill 那一条）原样留下，一件都没删。快档 1489 → 1490。

### 三样绿（本树，收尾 rebase 之后：main `6b91e85c`；读数取自 `00b61a13` 那一版，exe-sha256=`2e6103286657028b`，之后只多这一条票面的改动）

```
$ mise run build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v16\build\mmdm.exe

$ mise run test --tier fast --no-build -j 3
#20261110T194342Z-fast-j3 fast … @00b61a13 (dirty=no, branch=mig/v16, exe-sha256=2e6103286657028b …)
counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green

$ mise run test --tier self-test --no-build
#20261110T194554Z-self-test-j8 self-test … @00b61a13 (dirty=no, branch=mig/v16, exe-sha256=2e6103286657028b …)
counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green
```

### 最可能被推翻的一个决定

"请停"那一格住在内核层（`src/core/stop_request.h`），是一条进程级的事实，不是会话的一格、也不是借条上的一格：`SessionLender` / `WritingContext` / `ReadingContext` 一个字节没动，07 拆借条机器时不会跟这条撞。代价是它是一条"要有人读"的约定：正在跑的那一段不读它，kill 就收不了它——今天读它的有两处（CPython 的中断、`$MMDM_EXPORT_HOLD` 那条等待）。如果上游认为"谁都能读的全局格"比"算子层一个按名调用、线程安全的取消门"更坏，换法只有一个方向：把这一格搬到算子层当一条具名的门（那就进 07 的地盘）。

### 做不到的明写

- 一条不读"请停"那一格的长算子收不了场：取消到了它那儿也只是一个没人读的旗子。今天没有判据判"这样的算子有多坏"，因为判不了"哪一条算子该读它"。
- "端口那条线程永远不进口"靠这一次搬动（可查的 `grep`），不是靠类型：`Impl` 手上还拿着借条源（跑一段脚本要用它，而那是宿主线程上的事），将来谁在那条线程上写一次 `call` 仍然编得过。
- 那一格和"已排队的请求"是两份状态：kill 之后，`drain_once()` 先取取消、再取请求，靠的是一处次序，不是类型。
