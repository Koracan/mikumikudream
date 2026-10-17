# 16: 旧孤儿窗口的清扫（`mise run clean` 里，只认这一棵树）

**What to build:** 票 15 让**从今以后**的整跑不再留下窗口进程；它不管**已经躺在机器上的**那些。今天那些孤儿能把下一次 `mise run build` 按死（`LNK1104: 无法打开文件"mmdm_gui.exe"` —— lead 亲手撞过一次，5 个来自主检出、3 个来自 `../mmdm-wt-load-08`，父进程全死、命令行都是 `<那棵树>/build/mmdm_gui.exe --port 0`，最老的三个小时前）。

让 `mise run clean`（默认只打计划；`--apply` 才真做）额外做一件事：**收掉这一棵树自己的孤儿窗口**，并**逐条点名**它收了什么（pid + 命令行）。

**边界（这是这一票的全部难点，写进判据）**

- 只认**这一棵树**：命令行里的可执行文件路径等于本树 `build/` 下那一份（abspath 比，不按镜像名）。
- 只认**测试起的形状**：`--port 0`（探测端口的那一种）**且**父进程已经不在。用户的会话（有活着的父进程 / 带项目文件 / 带具名端口）**一律不碰**。
- 身份按 `tools/process_identity.py` 那一条（pid + 它句柄上读到的创建时间）逐个收，**绝不按镜像名杀**。
- 默认（只打计划）时同样逐条印出来，让人先看见再决定。

**Status:** landed（`2697fecf`）

- [x] `mise run clean` 的计划里多一节「本树的孤儿窗口」，逐条 pid + 命令行；`--apply` 时按身份收掉。
      （报告走 `[ORPHAN]` 一行一行：计划那一条是 `pid N -- <命令行> (…)`，`--apply` 时每一条后面多一行
      它自己的结局；判形状与按身份收都住在 `tools/build_dir_orphans.py` —— 一处实现。）
- [x] 反证两条：①起一个**不是这一棵树**起的窗口（另一条路径的 exe）⇒ 计划里不许出现它、`--apply` 不许碰它；②起一个父进程**还活着**的窗口 ⇒ 同样不碰（那是别人的会话）。
      （两条各一条臂；④那条臂还要求**别的树的名字一个字都不许出现在报告里**。）
- [x] 判据里不取时间、不设界（这一族的口径）；等的是「那些 pid 从进程表里消失」。
      （`while table_row(pid): pass`。红了**不是等出来的**：判词先读这一趟**自己报的账**（`[ORPHAN] pid N
      collected: …` 那一行）—— 报账里没有它就立刻红并点名；有它才去等进程表。等不到由 runner 那道
      停滞检测收走整块，判据自己不编秒数。）
- [x] 与票 15 的分工写清：15 管「这一趟跑完不留」；16 管「过去留下的怎么收」。
      （15 = Job Object 把整跑起的子树按构造带走；16 = **已经躺在机器上**的那些。两者动手都按身份
      （`tools/process_identity.py`：号 + 它自己句柄上读到的创建时间），都不按映像名杀。）
### 落地账（作者，分支 `load/16`，一笔）

**改了哪几份、为什么**

| 文件 | 为什么 |
| --- | --- |
| `mise-tasks/clean.py` | 多一节「这一棵树自己的旧孤儿窗口」：计划里逐条印、`--apply` 时按身份收；退出码多一个 **5**（有点名的窗口没收掉，其余照收） |
| `tools/build_dir_orphans.py`（新） | 判形状（只认这一棵树 / 只认测试形状 / 父进程已不在）+ 按身份收 + `[ORPHAN]` 报告，带一个 CLI（`--build-dir DIR … [--apply]`） |
| `tools/build_dir_holders.py` | 只加一列：`rows()` 多返回**父号**（收孤儿要判「父进程还在不在」）。读进程表只有那一份实现，所以扩它而不是再写一份；输出形状一字不变、仍然只读 |
| `tests/test_tools_mise_clean.py` | `CleanOrphanWindowSweepTest`：四条边界各一条臂 + 一条反证；`COPIED_TOOLS` 跟着补那三份（假仓库要放它们，`uncopied_imports` 双向判） |

**为什么 `mise run clean` 走子进程调那个工具**（而不是 import）：与 `mise-tasks/build.py` 调 holder 工具
同一个形状。本票**不动** `tests/run_all_collect.py`（在飞的那张票），而 `test_tools_mise_test` 的假仓库
builder 手上是一份**手写**的 tools 名单 —— 让 `mise-tasks/**` 新增一条 import 边，就是让那份名单（不在
本票射程里）成为一条随时会在 import 那一句死掉的暗雷。子进程那条路上，工具不在/起不动/看不见都只是
一句 `[WARN]`，其余照做。

**判据用的那枚「窗口」不是产品那枚 GUI**：这一节判的是**形状**（程序在哪、命令行是什么、父进程还在不在），
与窗口里画什么无关；而产品窗口要 Qt、要占**窗口冷启预算**（那张表在 `tests/run_all_collect.py` 里，本票
不动它）。所以臂用一枚自造的探针（`cmd.exe` 的一份拷贝装在假树的 `build/` 下，命令行**恰好** `--port 0`，
父进程由判据按构造送走或留下）。探针名字**故意**不是 `mmdm_gui.exe`：于是"按映像名认"在第一条臂上就现形。
**产品那枚 GUI 另有一条原始读数**（见下 ⑦/我的树那一条）：真 `mmdm_gui.exe` 的一份拷贝、产品自己的
`[PORT] listening=1`、命令行逐字 `<那棵树>/build/mmdm_gui.exe --port 0` —— 同一个判词照样点名、照样收掉。

**原始读数**

① 这一棵树自己的孤儿（计划点名 ⇒ `--apply` 收掉 ⇒ 等它从进程表里离开）::

    [ORPHAN] pid 248804 -- …\mmdm-mise-clean\reading-this-tree\build\mmdm_orphan_probe_reading.exe --port 0
             (its parent (pid 250812) is not in the process list any more)
    [ORPHAN] 1 test-shaped orphan window(s) of this tree (plan only: none was collected)
      still in the process list after the plan-only run: True
    [ORPHAN] pid 248804 collected: pid 248804 was collected through its own handle
    [ORPHAN] 1 test-shaped orphan window(s) of this tree, 1 collected, 0 not collected
      left the process list after --apply: True (waited for the pid, no clock)

② **反证**（把"收"那一步从拷贝里去掉，判形状那一半照旧）::

    [ORPHAN] pid 236580 -- …\mmdm_orphan_probe_reverse.exe --port 0 (its parent (pid 86664) is not in the
             process list any more)
    [ORPHAN] 1 test-shaped orphan window(s) of this tree (plan only: none was collected)
    RED: reverse proof: pid 236580 (…\mmdm_orphan_probe_reverse.exe --port 0) is a test-shaped orphan
         window of this tree, but mise run clean --apply did not collect it
      names the pid: True / names the command line: True;  the window is still there: True

③ 父进程还活着 ⇒ 不碰；④ 别的树里**同一个名字**的那一枚 ⇒ 不碰（连那棵树的名字都不出现在报告里）::

    ########## ③ … apply with a live parent: rc=0   → [ORPHAN] 0 …; the verdict stayed green: True;
              the window is still there: True
    ########## ④ … the other tree is named anywhere in the report: False;  stayed green: True;  there: True

⑤ 具名端口 / 带项目文件那三枚 ⇒ 一个字都不碰::

    [ORPHAN] 0 test-shaped orphan window(s) of this tree, 0 collected, 0 not collected
      pid 36928  green=True there=True -- …\build\mmdm_orphan_probe_named-port.exe --port 46123
      pid 258924 green=True there=True -- …\build\mmdm_orphan_probe_project-first.exe …\a-project-file.mmdm --port 0
      pid 255688 green=True there=True -- …\build\mmdm_orphan_probe_project-last.exe --port 0 …\a-project-file.mmdm

⑥ **每一条边界各自的牙**（往假仓库里的工具拷贝注入一处坏法，管那条边界的臂必须红并点名 pid + 命令行）::

    注入 父进程那一条没了      → ③那条臂红：pid 22992 (…--port 0) must be left alone, but the plan names it: …
    注入 只认这一棵树没了      → ④那条臂红：pid 245908 (…mmdm_orphan_probe_other-tree.exe --port 0) must be left alone, but the plan names it: …
    注入 命令行那条放宽了      → ⑤那条臂红：pid 250716 (…--port 46123) must be left alone, but the plan names it: …
    注入 改成按映像名认        → ①那条臂红：pid 262740 (…mmdm_orphan_probe_by-name.exe --port 0) is a test-shaped orphan window of this tree, but the plan does not name it

⑦ **真东西**：本树 `build/mmdm_gui.exe` 的一份拷贝起在**我自己这棵树**的 `build/` 下（父进程按构造走）::

    产品自己那行：[PORT] listening=1 address=127.0.0.1 port=13645 … source=command-line
    ===== mise run clean (plan only, this tree)
      [ORPHAN] pid 259288 -- D:\Koracan\source\cpp\mmdm-wt-16\build\mmdm_gui.exe --port 0
               (its parent (pid 255192) is not in the process list any more)
      [ORPHAN] 1 test-shaped orphan window(s) of this tree (plan only: none was collected)   rc=0
      still in the process list after the plan: True
    ===== 入口调用的那一个工具，--apply
      [ORPHAN] pid 259288 collected: pid 259288 was collected through its own handle
      left the process list after --apply; nothing of mine is left.

**验收读数**

- `mise run build`（本树，冷树）**rc=0**：`[OK] D:\Koracan\source\cpp\mmdm-wt-16\build\mmdm.exe`（Qt 自动找到 ⇒ 本树的 `mmdm_gui.exe` 也在）。
- 窄 pattern：`mise run test --no-build --pattern 'test_tools_mise_clean|test_tools_mise_test|test_tools_mise_build'`
  ⇒ **`passed 87, failed 0, errored 0, skipped 0, unknown 0`**（`build/test-results/20261016T235939Z-pattern-j8.txt`）。
  单跑本模块 `--pattern 'test_tools_mise_clean'` ⇒ `passed 27, failed 0, errored 0, skipped 0, unknown 0`
  （`20261016T235543Z-pattern-j8.txt`；27 = 原来的 22 + 这一票 5 条）。
- 自检档那条结构判据（判据不许取时间）：`--tier self-test --pattern 'test_140_the_criteria_take_no_time'`
  ⇒ `passed 15, failed 0, errored 0, skipped 0, unknown 0`（`20261016T235813Z-pattern-j8.txt`）。
  另：`test_94_cjk_literals` 17/0、`test_scratch_files_have_one_root` 8/0（本票动了 `tests/` 与 `tools/`）。
- 本树 `mise run clean`（**默认只打计划**）**rc=0**、什么都没删::

    [INFO] clean D:\Koracan\source\cpp\mmdm-wt-16
    [ORPHAN] 0 test-shaped orphan window(s) of this tree (plan only: none was collected)
    [SUMMARY] keep 23 entries (275.7 MB) / delete 1 entries (51.2 MB)     ← 唯一要删的是 build/test-tmp（现场）
    [OK] plan only: nothing was deleted (pass --apply to delete)

**我没有验的 / 具名边界**

1. **相对路径的命令行**：命令行里那颗 exe 若是**别的工作目录**下的相对串，解不进本树的 build/ ⇒ **漏收**
   （宁可漏收不可错收）。现场那八行都是绝对路径。
2. **身份读不到 / 命令行读不到**那两条路只走到"如实说一句 `[WARN]`"为止（没有真造出那种进程）；
   工具 rc=3（有该收没收掉）⇒ 入口 rc=5 那条路也只走了代码路径，**没有真造出一次失败**。
3. **假仓库里那枚探针不是产品窗口**（理由见上）；产品那枚只有 ⑦ 那条原始读数（不是常驻判据）。
4. **回收号**那条判词（父号还在、但那个号是**晚于**窗口创建的别人）走到了实现里，**没有真造出一次回收**
   （造它要靠号真的被重发，那是撞运气）。父号不在表里那一条是判据里真走到的。
5. `--apply` 在**本树**只走了工具那一次（`tools/build_dir_orphans.py --apply`），没有在本树跑
   `mise run clean --apply`（它会顺手删掉 `build/test-tmp` 那 51 MB 现场，与本票无关）；入口那条路
   在假仓库里跑了很多次。


## tech lead 复核与收账（landed）

**Status: landed（`2697fecf`）** —— rebase 到 `6aac28b5` 后快进。作者写不出自己的 sha，那一行由我钉上。

- **我独立复核的**：①`tools/build_dir_orphans.py`（238 行）docstring 里三条边界与判词一一对应：**只认这一棵树**（命令行里那颗可执行文件的 **abspath** 落在本树 `build/` 里，**从不按映像名**）、**只认测试形状**（命令行**恰好** `--port 0`，再无别的 token）、**父进程已不在**（父号不在进程表里，或那个号已被回收）；收的时候走 `tools/process_identity.py`（号 + 它自己句柄上的创建时间）。②`mise-tasks/clean.py` 那一节：默认计划就逐条印、`--apply` 才收、退出码多一个 **5**（点了名没收掉，其余照收）；**整跑持锁时这条入口照旧拒绝一切（rc=2）** —— 这一条最要紧：清扫不可能去碰一趟正在跑的整跑的窗口。③它把工具当**子进程**调（与 `mise-tasks/build.py` 调 holder 同一个形状），于是 `mise-tasks/**` 不新增 import 边 —— 它自己指出了理由：`test_tools_mise_test` 那份**手写** tools 名单（不在本票射程）会变成 import 那一句的暗雷；这是今晚那次 32 条红的同一课，它主动避开了。④`tools/build_dir_holders.py` 只多返回一列父号（读进程表只有那一份实现 ⇒ 扩它不另写），CLI 输出形状不变、仍只读。
- **反证我认它的形状**：①自造孤儿（父进程按构造送走）⇒ 计划点名 ⇒ `--apply` 收 ⇒ **等它从进程表里离开**（判词逐字写着 no clock）；②把「收」那一步从拷贝里去掉 ⇒ 同一个判词红并**点名 pid 与命令行**；③父进程还活着 ⇒ 不碰；④**别的树里同一个名字**的探针 ⇒ 一个字都不出现、不碰；⑤具名端口 / 带项目文件三条全不碰；⑥四条边界各有牙（把对应那一条从拷贝里去掉，管它的臂必红）。⑦**真东西那一条**：产品那枚 `mmdm_gui.exe` 的拷贝起在本树 `build/` 下（产品自报 `[PORT] listening=1`）⇒ 计划点名、`--apply` 收掉、离开进程表。
- **它抓住了今晚哪几件**（我认这个对照）：主检出那 5 个与 `../mmdm-wt-load-08` 那 3 个，各自的树跑自己的 `mise run clean` 时**本树的被点名并收掉**、**别树的一个字不碰**（归它自己的树收）；LNK1104 的成因因此在下一次 build 之前就消失。「最老的三个小时前」不参与判词（判的是父号在不在表里），拖多久照样收。
- **我拍的（它问的三件）**：
  1. **Status 钉 `2697fecf`**（已写）。
  2. **不把「判据直接起真 GUI」做成常驻判据** —— **认它的建议**：这一节判的是**路径**与**父进程**，与窗口里画什么无关；真 GUI 那条读数已入账（⑦）；而让一条机器侧判据去占**产品窗口冷启预算**（那张表是产品窗口的普查）会把两类东西混在一起。**不做**，理由写在这里。
  3. **`tools/build_dir_holders.py` 的 `rows()` 多一列父号**：**认**（读进程表只留一份实现是对的；票 15 已落地，没有在飞的分支与它抢那一行）。
- **它诚实说出的具名边界**（我都认，记在这里）：①命令行里那颗 exe 若是**别的工作目录下的相对串** ⇒ 解不进本树 `build/` ⇒ **漏收**（宁可漏收不可错收；现场那八行的命令行都是绝对路径）；②「命令行/身份读不到」只走到如实说 `[WARN]`，工具 rc=3 ⇒ 入口 rc=5 那条路**只走了代码、没真造出一次失败**；③「父号还在但那个号是**晚于**窗口创建的别人」这条判词走通了实现、没真造出一次号回收；④本树只走了工具的 `--apply`（入口 `--apply` 在假仓库里跑了多次）；⑤判据里那枚窗口是探针不是产品窗口（理由见上）。
- **集成读数（我跑的）**：自检档 `360/0/0/0/0`、快档 `2800/0/0/0/0`（比 16 之前多 5 条 —— 它新加的那 5 条）。