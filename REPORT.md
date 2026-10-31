# 03: --session stop 按进程号收尾

## 落地形状

`--session stop` 不再打开 socket、不再发任何请求。它读已发布的端口文件，取里面的 pid，按进程号收尾：

- pid 打不开（`ERROR_INVALID_PARAMETER`：不在进程表里）=> 判陈旧：点名 port / pid、「removed instead of
  being trusted」、rc=2、把文件删掉；
- pid 是**本程序**（`QueryFullProcessImageNameW` 与自己的可执行文件逐字同名，忽略大小写）=> 收：
  `TerminateProcess`，然后在那个进程句柄上等一次 `WaitForSingleObject`（句柄 signaled 就是它已结束、
  已从进程表里消失），再删端口文件；
- pid 不是本程序 => 具名拒绝，进程不动、文件不动（窗口宿主就落在这一支，见下）；
- 文件里没有 pid => 具名拒绝（没有可收的进程），文件不动，下一次 start 仍会按线上判据处理它。

成功那一行仍是 `[SESSION] stop address=… port=… protocol=… pid=… authentication=none exit_code=0 reason="…"`：
address、port、protocol、exit_code 都在，另外把 pid 也写上（这一票收的就是那个号）。

改动文件：

- `src/cli/session_host.cpp`：重写 `stop_the_host()`；新增进程判据（`look_for_the_published_process` /
  `stale_process_text` / `stop_line`）与 UTF-8 收窄 helper；删掉只给旧 stop 用的 `it_has_gone_away()` 与
  `kPollMs`。没有新增注释（这段代码的名称与类型已经说明为什么这样写）。
- `src/cli/main.cpp`：`--session stop` 的帮助行改成「end the background host this data root published,
  and its file」。
- `src/control` 一个字没动。

## 今天「陈旧端口文件」靠哪一条判断；这一票复用了它还是补了它

今天的判据在 `look_for_the_host()` 的 `HostHere::Stale`：拿文件里的 port **连一次、发一条
`{"op":"status"}`**，只有答案里的 `protocol` 等于本程序的协议号才算 `Alive`；连不上、答不出、协议不对
都算 `Stale`，并且当场把文件删掉（`--session start` 与 `--session host` 两条路都走这一处）。旧的
`--session stop` 也先走这一处，再用 `quit` 的答案决定收不收。

这一票**补了一条**，没有复用那条线判据：stop 不再上线，所以「那个 pid 还在不在进程表里」这一条落在
`OpenProcess` 上。两条判据今天同时存在，各自回答各自的问题：start 问「这份数据根上有没有一台在答的宿主」，
stop 问「文件里那个进程还在不在」。正常情形两者同结论；不同结论时的行为是：pid 不在而端口有人答 => stop 按
陈旧处理，删文件、rc=2（验收第 2 条要的正是「一份指向已经不在的进程的文件不冒充活宿主」）；pid 在但不是
本程序 => 拒绝，不动。start 那一侧一个字没改。

## 选了哪一种收尾；无窗口宿主今天有没有信号处理

选的是**按进程号 `TerminateProcess`**，不是信号。

今天无窗口宿主**没有任何信号处理**：全仓没有 `SetConsoleCtrlHandler`、没有 `signal`/`SIGINT` 的安装点
（唯一一处带有 signal 字样的是 Python 解释器中断的注释）。它的主循环只由一条具名 `quit` 结束，而
`--session start` 也没有给子进程建新的进程组，所以 Ctrl-Break 没法只发给它；要加一条真信号就得改启动参数与
主循环，票里不要求。`TerminateProcess` 之后宿主自己的收尾（离屏会话的设备归还、删端口文件）不再运行，
这两件事分别由「进程退出」与「CLI 删文件」承担；`--session start` 那条 5 s 有界等待里本来就用
`TerminateProcess` 收子进程，这里是同一形状。

等待形状只有一处：`TerminateProcess` 之后在那个**进程句柄**上等一次 `WaitForSingleObject(kStopWaitMs)`。
事件是「那个进程结束了」；10 s 只是等不到就报「判定为否」的界，不是拿时长当判据，也没有 sleep 轮询。

## 窗口宿主那一半（核实的结论：按进程号也成立，但这里不收它）

核实：端口文件里那个 pid 是窗口进程，它当然也是一个进程，`TerminateProcess` 一样收得掉。但票面说窗口宿主
的生命归窗口、既有形状是拒绝，所以这里选择**不收**。判据来源是：那个 pid 的映像不是本程序（
`build/mmdm_gui.exe`），而 `--session stop` 只收本程序自己起的后台宿主。于是它打一条具名拒绝，带
`127.0.0.1:<port>`、pid、映像路径、「a host with a window lives until that window closes」、「nothing was
done」，rc=2、stdout 为空、进程活着、端口文件保留。端口上那条 `quit` 的拒绝（`ControlPortLifeOwner`）与
关窗那条内部门一个字没动；`tests/test_92_kill_and_the_control_class.py` 的窗口那一臂原样判这些，绿。

顺带一条安全性：结束前先验明「这个 pid 就是本程序」，所以一个被回收给别人（或手写）的 pid 不会被误收；
一个不是本程序的 pid 只会得到拒绝。残留风险只剩一条：pid 被回收给**另一个本程序进程**时，端口文件里没有
第二样身份度量（它只带一个 pid），那两个进程在进程表上分不开 —— 这是「按进程号收尾」这条路的边界，不是这
一票能补的。

## quit 的发送者

产品里没有任何一处再发 `{"op":"quit"}`：stop 现在是纯进程 / 文件操作。`grep quit src/` 剩下的只有声明
表那一行、dispatch 的分支、以及窗口动作名。`quit` 请求本身按票留着不删，收尾票删。

## 判据改动

- `tests/test_133_the_first_windowless_host.py`：删 `TheQuitReallyGoesTest`（「只答不退的 quit 让
  --session stop 等满 10 s 报判定为否」）与它的 block。它判的是线上一条答复，stop 不再上线，这条读数没有
  对应物；`MMDM_CONTROL_PORT_QUIT_FAULT=answer-only` 从此只影响 `quit`，不再影响 stop。留下
  whole-path 的 stop 一条（pid 不在、端口不再答、stop 行的 port 与 exit_code）。
- `tests/test_136_the_host_lives_once_per_data_root.py`：`test_stop_takes_that_host_down_with_two_requests_waiting`
  改成 `test_stop_takes_that_busy_host_down_by_its_process`：宿主线程被一条按住的导出（`MMDM_EXPORT_HOLD`）
  占住、队里两条在等时，stop 仍把它收掉。不再判「排队两条各拿一句具名拒绝」（stop 不再替它们答，连接随进程
  一起断），改判 stop 行的 exit_code/port、pid 不在、端口不再答、文件不在。类名改成
  `TheExitAndTheBusyHostTest`。
- `test_135`（只把 stop 当收尾）与 `test_92`（窗口宿主拒绝那一臂）原样绿。
- 反证与正控：陈旧那两条（手写一份指着死 pid 的文件、带空格的那一份）是从外面伪造的输入，判「文件不被
  信任且被点名清掉」；「stop 把一台忙宿主收掉」这条的正控就是它自己，反证要么把 exe 换掉、要么改盘上的
  端口文件（后者已由陈旧两条覆盖），没有为了让它变红在产品里开任何开关。

## 读数

- 先红：`mise run test --tier fast --no-build --pattern 'test_133*.py|test_136*.py'` =>
  `passed 37, failed 1, errored 1`：`TheQuitReallyGoesTest…: 0 != 1` 与
  `test_stop_takes_that_host_down_with_two_requests_waiting: ConnectionResetError`（stop 现在按进程号收，
  不再给排队的两条回答案）。
- 改完同一趟：`passed 38, failed 0, errored 0, skipped 0, unknown 0` => green。
- `test_92*.py|test_135*.py`：`passed 91, failed 0, errored 0, skipped 0, unknown 0` => green。
- `mise run build` => `[OK] …\build\mmdm.exe`。
- `mise run lint` => rc=0（无输出）。
- `mise run test --tier fast -j 4` => `passed 2473, failed 0, errored 0, skipped 6, unknown 0` => green。
  （中间有一趟是 `unknown 389`：那一趟跑的时候我改了 `tests/` 里的文件，runner 的「跑的时候源码变了」
  守卫把它收走了；停手、树稳定后重跑的读数就是上面这一条，不是产品红。）

## 手工现场

- 起一台无窗口宿主 => 端口文件有 port / pid => stop => rc=0，stop 行带 address/port/pid/exit_code=0，
  pid 从进程表消失，端口文件不在，下一次 start 正常起。
- 手写一份指着 `pid 424243` / 死端口的文件 => stop rc=2，stderr 点名 `127.0.0.1:54321` 与 `pid 424243`、
  说文件已删；随后 `--session start` rc=0。
- 起一台窗口宿主（`mmdm_gui.exe`）=> stop rc=2，stderr 点名 port / pid / 映像
  `…\build\mmdm_gui.exe`、含「a host with a window lives until that window closes」与「nothing was done」；
  窗口进程活着，端口文件保留。
