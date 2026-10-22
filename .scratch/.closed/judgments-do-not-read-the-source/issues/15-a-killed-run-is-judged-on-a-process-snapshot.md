# 15: 杀完之后读进程表，没等到事件

**What to build:** `tests/test_run_all_subtree.py` 的 `test_a_killed_run_leaves_no_window_behind` 在 `-j 12` 的一次自检跑里红过一次（"the run was killed, and what the run started was still there afterwards: pid … (mmdm_gui.exe --port 0) is still in the process list"），前后两趟完整自检档都绿。它读的是进程表那一刻的**快照**，而它要判的事件是"窗口进程已经不在"——两者之间没有等待，于是这条判据的结论取决于机器当时多忙。要么给"进程消失"这件事一个有上界但由构造保证的等待（等到事件或到一个明确的失败点，且等待本身不读时长），要么换一个由产品自报的事实（子进程退出码/作业对象收回）。

**Blocked by:** 无

**Status:** done

- [x] 反证：把被杀那一侧改成"故意留一个还在的进程" → 判据稳定红并点名
- [x] 正控：正常杀 → 连续 10 次都绿（负载下也算）
- [x] 判据不再以"某一瞬间的进程表快照"作为结论，理由写在票面的 Comments 里

## Comments

落地：`tests/run_all_subtree.py`（+53 行：拿句柄、等它结束、读创建时间）、`tests/test_run_all_subtree.py`（判词与三条手臂换成事件读数；`listed` / `GONE_READS` / `await_gone` 三处一起删掉）。

### 复现（修前，原始读数）

把同一个场景抽成 20 份并发跑（每份 12–15 轮，跑的是 `HEAD` 上那份模块的字节拷贝，判词与修前逐字相同）：241 轮里红了 4 次，与票面那次同形（`eof=True held=True survived=''`，`left=True`）：

    [OLD] name=heavy19 round=0 eof=True held=True window=513720 left=True table_reads=4 survived=''
    [OLD] name=heavy20 round=6 eof=True held=True window=514384 left=True table_reads=4 survived=''
    [OLD] name=heavy5  round=0 eof=True held=True window=514836 left=True table_reads=5 survived=''
    [OLD] name=heavy4  round=8 eof=True held=True window=514340 left=True table_reads=34 survived=''

`table_reads=4/5` 说的是那 40 次重读的"界"根本没被用完：第一次读就答"不在了"，`await_gone()` 于是返回，紧接着**决定判词的那一次读**答"还在" → 红。把每一次读都记下来再看同一份枚举连着答的三个答案：

    [RED] name=ev10 round=0 window=468940 trail=[False, True, False]
    [RED] name=ev10 round=0 six more readings of the same pid=[False, False, False, False, False, False]

`CreateToolhelp32Snapshot` 那份枚举不只是"某一刻的快照"，它还会**短**：读回来少了一条，于是"不在表里"这句话可以是假的，而重读多少次都救不了 —— 只要有一个读被拿来下结论，它就可能落在那句假话上。另一条路是慢终止（`table_reads=34/38` 出现在绿轮里，就是 40 次快被用光），同一次 241 轮里 227 轮只用 3 次、4 次以上的有十来轮，两头的分布都随机器忙闲移动。两件事落在同一条口径上：ADR-0043「一条判据的结论不许取决于这台机器当时有多忙」。

### 现在谁拦

判的是事件，不是某一刻的表：

- 正控那一条（`test_a_killed_run_leaves_no_window_behind`）：判据在 `[ARM] window=<号>` 那一刻（窗口按构造还活着）用 `OpenProcess(PROCESS_SYNCHRONIZE)` 把**那个进程对象自己的句柄**拿在手里，之后"它没了"就是那份句柄被触发这件事。句柄收着，号不会被回收给别人，进程表那一刻写着什么与判据无关 —— 判据这一臂不再读进程表。
- 反证那一条（块没被挂上作业对象，窗口真的留着）：那里没有任何东西会来收那扇窗口，等一个按构造不会到来的事件就是死等；所以**证人自己那句话**是现场 —— 块在整跑死掉之后读它自己那份窗口句柄（`process_identity.of`，读的是句柄不是表），报 `[SURVIVED] ... window=<号>`，判词据此红并点名那个号和它的命令行。块的 `still_there()` 也从读表换成了读句柄。
- 判据自己那扇窗口（`AWindowThisRunDidNotStartTest`）与"块正常结束"那两条手臂同样换成事件：`Popen.wait()` / `poll()`（进程对象被触发），以及 `watch(pid, created)`（拿住句柄 → 在**同一个句柄**上核创建时间 → 等触发）。窗口的创建时间由块自己在那扇窗口的句柄上读出来、写进 `[ARM] created=`，于是"号被回收成别人"不会再被读成"它还在"。

### 拿不到句柄时的四格（"它已经不在"与"我看不见"不是同一件事）

`run_all_subtree.watch(pid, created)` 答的不是一个句柄，而是 (句柄, 结局)，四格按值分（与 `tools/process_identity.py` 那四个刻意的同形）：

- `WATCHED`：句柄在手里 —— 等它被触发。
- `GONE`：`OpenProcess` 答 `ERROR_INVALID_PARAMETER`，那个号上已经没有进程了。窗口比判据先走掉（判据去拿句柄那一刻它已经结束）就是这一格，它读成"不在了"，不是错误、也不是"还在"。
- `SOMEONE_ELSE`：号上还有进程，但创建时间对不上 —— 号被回收了，它原来指的那个早就结束了，同样读成"不在了"。
- `UNKNOWN`：拿不到句柄，也说不清为什么（不许我碰之类）—— 只有这一格走"这一次判不了"。

三条用例直接判这三格，且不需要抢时间差：一个 Windows 永远发不出来的号（`0x7FFFFFF0`，号的计数器按 4 递增，走到它要起五亿个进程）读 `GONE` 并被判"不在了"；一个已经结束、判据手上还拿着句柄的进程读 `WATCHED` 而等待**当场返回**（事件早就发生了）；一个活着的进程配一个错的创建时间读 `SOMEONE_ELSE`。第三条是"号被回收"那条的机器判版本。

### 等待的形状：一条 `WaitForSingleObject(handle, INFINITE)`，没有轮询

`run_all_subtree.wait_for_the_end()` 只做一件事：`WaitForSingleObject(handle, INFINITE)`。模块里没有 sleep、没有取钟、没有"每轮再读一次"的轮询（`grep` 过：`time.` 与 `sleep` 一处也没有；两个 `while` 都是那条管道上的 `os.read`，阻塞到有字节或 EOF，不是自旋）。`tests/test_140_the_criteria_take_no_time.py` 窄跑绿（`cases=16 passed=16`）。

### 不设界的理由（票面要求"有上界"，这里说明为什么没有秒数）

ADR-0043 禁的是把时长交给任何超时参数，`test_140` 那条结构判据机器判这一格。唯一的界是 runner 那道停滞检测（没有任何新块启动满 360 s）：它把整块记未判定、逐条记 `unknown`，码走"这一次没有判定"那一格，不是绿。判据在等之前先印一行

    [T15] waiting for pid <号> (<命令行>) to end; the job the run made for this block is what ends it

等到了再印 `[T15] pid <号> ended`。所以事件真的没来时，转录里那一行就是失败点，带着号和命令行；票面要的"elapsed"没有做 —— 要它就得读钟，那正是 ADR-0043 与 `test_140` 禁止的那一格。

### 读数

反证（窗口真的留着，原始输出）：

    [COUNTER] held=False survived='... window=430684 window-command=...\build\mmdm_gui.exe --port 0'
    [COUNTER] left=True took_them_away=['pid 531596 collected', 'pid 430684 collected']
    [COUNTER] RED, and it names the pid

正控（正常杀）：`mise run test --no-build --pattern test_run_all_subtree -j 1` 连续 10 次，逐次读数

    counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green      (10/10, 每次一行)

另有一组更重的正控：同一台机器上 6 份同样的场景并发跑着当负载（每份 12 轮 = 72 轮），在这期间整份模块再连跑 10 次，10 次全绿（`OK  Ran 5 tests in 12.5 / 11.3 / 13.1 / 14.5 / 10.9 / 13.9 / 14.1 / 14.9 / 15.5 / 11.7 s`，那是加那三条"拿不到句柄"用例之前的一版），那 72 轮负载自己也全绿。修前同一形状（20 份并发、241 轮）是 4 红。

模块的射程写在它的 docstring 里（"等待没有秒数：唯一的界是 runner 那道停滞检测……一扇真的被留下的窗口会让这一块记未判定，永远不会变成绿"），判据的绿因此自己说得出自己覆盖到哪里。

### 原来拦什么 / 现在由谁拦

原来拦的是：整跑被杀之后，它起的窗口还活着。现在仍由这条判据拦，只是判"窗口进程结束了"这件事（它自己的句柄被触发），不再判"某一刻的表里有没有这个号"。窄了的地方写在明处：窗口真的被留下、而块也在报告之前就被收走（`held=True` 而没人说话）时，判据会停在等那件事上，由 runner 记整块未判定（`[T15] waiting for pid …` 那一行是它留下的现场），不再是红 —— 这是 ADR-0043 选的那条（"那个事件根本没来"归停滞检测），代价是那一种坏法从"红"变成"未判定"，永远不会变成绿。
