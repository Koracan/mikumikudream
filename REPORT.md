# 02 报告：Python 侧长出三格

## 三格造出来了，形状如下

宿主跑一段 Python 时自己填的那份记录（`ScriptReport`，在 `src/cli/embedded_python.h`）多了四格：

- `result_json`：命名空间里那个全局变量 `result` 写成 JSON 的样子。初值 `{}`（宿主起不来、脚本没跑起来时也是它），
  写不成时是空串。
  任何可 JSON 化的值都收（不限对象）：`None`/`bool`/`int`（任意精度）/`float`/`str`/`list`/`tuple`/`dict`。
  dict 的键必须是 `str`。
- `result_problem`：写不成时的那一句，点名路径与那里的类型，例如
  `the value at result["outer"][0]["inner"] is of type set, which has no JSON text`。
  自指或过深（128 层）的容器也走这一格——否则一条自指的 list 会把这一次执行和它占着的那条线程拖死。
- `stderr_text`：这一次写往 `sys.stderr` 的全部文字；未捕获异常的 traceback 接在后面。
  `report.traceback` 那一格照旧，一个字都没搬。stderr 这一侧不写穿到真的 stderr（stdout 那一侧的写穿照旧）。
- `interrupted`：这一条是打断结束的——宿主在它跑着的时候收到过一次打断（`interrupt_running_script()`），
  而它最后停在未捕获的异常上。`interrupt_running_script()` 现在先落这个事实再置 CPython 的旗标；
  只置旗标的执行结束之后，谁也说不清它是被打断的还是自己抛的。
  端口那一张票取的就是这一格，不必从端口这一侧猜布尔。

命名空间那一格：`preset_result_global()` 是唯一实现，`PythonHost::fresh_globals()` 与每一条请求的
`ScriptInterpreter::run()` 都调它——前者保证交出去的命名空间是完整的，后者保证复用命名空间的那条旧路上
`result` 也是新的（每条请求一份新的空对象，不是一份共用的）。
`ScriptInterpreter::run_fresh()` 是「一条请求一份新的命名空间」那个入口：先丢掉上次的命名空间，再跑。
旧的 `run()` 原样留着（攒着上一次的名字，那是旧答案 `namespace: reuse` 要用的一格）。

## 旧答案为什么一格没动

`ScriptReport` 是宿主内部的记录，不是线上那封答案：`control_response_json()` 读的是 `PortOutcome`，
它由 `control_port_dispatch.cpp` 从 report 里那几个既有格里搬过去。新增的四格在那里没有读者，
所以今天的每一条请求答出来仍逐字节是原来那封。`text`（stdout）、`traceback`、`exit_code`、`refused`、
`refusal`、会话账那三格的算法一行都没有改；表达式 repr 拼进输出这条隐形出口也留着
（判据里 `result-bare` 那一条守着它，且它不妨碍 `result` 这一格）。

## 判据

`tests/test_380_the_python_side_grows_three_cells.py` + 器械 `tests/test_380_the_python_side_grows_three_cells.cpp`
（目标 `python_side_cells_test`，声明在 `src/cli/CMakeLists.txt` 的测试那一层）。

为什么挂在器械上而不是线上：这条线上今天没有 `result` 与 `stderr` 两格（它们在后面那一张票里才上到答案），
所以判据读不通线。器械链的是宿主自己那三份 `embedded_python*` 源文件，跑的是真的 CPython，
打出来的是宿主自己填的那份执行记录——十个 CASE 行，每行一份 JSON 读数，判词全在判据那一侧
（期望值来自这一批的规范，不是被测实现自己造）。

判的是：`result` 交出来的东西等于脚本放进去的东西（含 unicode、嵌套、大整数、`None`、`False`）；
不可序列化时点名的是那个键与那个类型；stderr 上的文字与 traceback 都落在 `stderr_text` 里，
而且没有落进 stdout 那一格；两段先后跑的脚本之间没有变量漏过去（`run_fresh` 两次）；
被打断的那一条 `interrupted` 为真、traceback 里是 `KeyboardInterrupt`；没人打断的那一条为假。

判不了的两件事，写在这里而不是立一条只为此存在的判据：
- 这几格怎么上到线上——那是后面那一张票的事，本票不碰端口那五份文件。
- 旧答案逐字节不变——本票只在报告里说清它为什么没动，真正判它的是既有的线判据（`test_138` / `test_139` /
  `test_92` 等）在快档里的那几条。

反证只能从外面伪造：八条各在读数上改一格（把 `result` 里的值换成脚本没放过的、把点名的类型换成 `dict`、
拿走表达式 repr、清空 stderr、把 traceback 从 stderr 里拿掉、把两段之间的变量算成漏过去、
把被打断的那一条改成普通崩溃、把没人打断的那一条改成被打断），每一条都必须让判据红并点名是哪一个 CASE。

### 三次原始输出

两次红都是把产品里那一处行为临时拿掉再跑（不是加一个为了变红而存在的开关），跑完原样放回去、重建成绿。

红 1（把「traceback 拼进 stderr」那一行拿掉）：

```
FAIL: test_every_case_reports_the_three_cells_and_the_kill_fact
AssertionError: Lists differ: ["result-crash: the traceback does not lan[171 chars] ''"] != []
- ["result-crash: the traceback does not land on stderr: ''",
-  'stderr-traceback: the traceback does not land on stderr after that text: '
-  "'ERR-BEFORE\n'",
-  "interrupted-run: the interrupt's traceback is not on stderr: ''"]
```

红 2（把「这一条是被打断的」那一格钉成假）：

```
FAIL: test_every_case_reports_the_three_cells_and_the_kill_fact
AssertionError: Lists differ: ['interrupted-run: this run was interrupted and the record does not say so'] != []
```

绿（改回来之后，9 条用例全过；`mise run test --tier fast` 见下）：

```
[INFO] tier=fast jobs=4 pattern=test_*.py elapsed=573.1s perf=0
[RESULT] passed 2483, failed 0, errored 0, skipped 6, unknown 0
counts: cases=2489 passed=2483 failed=0 errored=0 skipped=6 unknown=0 => green
[OK] tests
```

这一次快档里，判旧答案的那几条都在且都是绿的：`test_138_run_script_really_runs_on_a_windowless_host`（14 条）、
`test_139_the_flight_can_be_held_open`（4 条）、`test_92_control_port` / `test_92_kill_and_the_control_class` /
`test_92_what_the_port_runs` / `test_92_limits_and_preferences` / `test_92_window_follows_the_port`、
`test_91_console_and_executor`（21 条）、`test_186_the_probe_takes_a_script`（4 条）。
本模块在这一次里是 9 条用例、一个块、0.9 s。

## 注释

新增的注释只有四处，各一处理由：三格各是什么（名字说不全，尤其「写不成时是空串」与「traceback 接在后面」）、
打断这件事实为什么要落在提打断的那一处（只置旗标就没人分得清被打断与自己抛）、
result 写 JSON 为什么要带路径与深度闸门（报错要点得出哪个键；自指容器会拖死线程）、
以及 `run_fresh` 与旧 `run` 的分界（旧的那条攒命名空间是旧答案要用的一格）。

## 没做的事

- 端口那五份文件一个字没动；`run_script` 的答案怎么交出这三格是后面那一张票的事。
- 表达式 repr 那条隐形出口没删（收尾那一张票删）。
- 没有为了让判据变绿在产品里加任何开关。
