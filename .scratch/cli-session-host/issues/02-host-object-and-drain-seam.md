# 02: 宿主对象与排水口

**What to build:** "一个进程里至多一台宿主"成为类型上的事实：宿主持有会话、控制端口与那条串行队列，并把"谁跑队列里那条请求"作为一条**声明**（排水口）；窗口宿主接上它，用窗口线程的定时器排水，于是窗口成为附着在宿主上的视图。端口那条路的行为逐字节不变。

**Blocked by:** 01

**Status:** landed（落地：main `838b8e4a` + 补账 `3f2cc1e9`，两笔；rebase 到 main 后线性合入）。**tech lead 复核**（独立于它的自测：先在它那棵树里重跑，再把它合进主树跑集成档）：

- **快档**（它那棵树，commit `4a333027`）`passed 2620, failed 0, errored 0, skipped 0, unknown 0`（`…-fast-j8.txt`，我这趟 268.5s）；
- **全量档**（主树集成）`passed 3022, failed 0, errored 0, skipped 0, unknown 0`（`build/test-results/20261014T173022Z-full-j8.txt`，731.4s，perf=35 —— 同一台机器上另有拆长文件那棵树在构建 / 跑判据，这个数偏大是争用，不是回归）；
- **自检档** `passed 260, failed 0, errored 0, skipped 0, unknown 0`（`…-self-test-j8.txt`，108.0s）；
- **库图**我独立复核过：`mmdm.exe` 的链接行里有 `mmdm_control.lib` + `mmdm_session.lib`、**Qt 库 0 命中**；`src/control` 那几个 TU 的编译命令里没有 Qt 的 `-I`、没有 `src/gui` 的 `-I`；
- 补账那笔"**逐字搬家**"我自己对过：`147accc5:src/gui/session_executor.cpp` 里那 66 行与 `src/session/session_state_json.cpp` 里那 66 行 **rstrip 后逐行相同**；"只有一处渲染"我也 grep 过（定义一处 + 两个调用点）。

**三条要我拍的（它报上来的）**：

① **state 那一块经视图进来：我退回过一次，现已闭合**。当时的形状是"唯一那份渲染住在界面层 TU"，共享那一半自己答不出会话读数 —— 而票 03 要的正是"没有界面层的宿主答出会话状态"，再写一份就是两处同样的逻辑。已让它把渲染搬进共享那一半（现在是 `src/session/session_state_json.*`，不链 Qt），界面层与端口核心都调同一份，字节一个字没变；`HostView::session_state_json()` 这条缝**留着** —— 每台宿主自己报它那两格（`has_window` / `surface`），正是"有没有真窗口由宿主的报告说"的形状。
② 排水口今天只有窗口宿主那一份实现：**认**（第二台宿主是票 03 的事）。
③ 界面层那半的 pid 由 `GetCurrentProcessId()` 换成 `QCoreApplication::applicationPid()`（同值同格式）、`ws2_32` 的 link 边跟着 socket 调用搬进 `mmdm_control`：**认**。

**tech lead 另记两条**：

- **命名空间**：共享那一半仍叫 `mmdm::gui`（`AppSession` 也在里面）—— 这是票 01 留下的形状；改名是"名字住址"的整体搬家（会牵动一百多处引用），**本 feature 不做**，留给将来单独一票。
- **一笔观察（不是这一票引起的，登记在案）**：实现者那趟 8 路并行快档里 `tests/test_98_mcp_can_act.py` 的 `TheUndoStackMovesTest` 红过一次 —— 它现场摊出来的 `package/mmdm.exe --data-dir` 那一次没打出 config 那一行（判词 `answered rc=0 without a config directory line`）；单独跑 test_98 = 35/0、整档重跑 2620/0 ⇒ 看着是**并行摊包 / 拷贝竞态**。我这两趟快档与集成档都没复现。先不动判据；若再复现，按 `diagnosing-bugs` 走一遍再定谁的责任。

- [x] 端口那条路逐字节不变：排队、"忙 = 排队"、控制类请求绕过队列、杀掉正在跑的那条活的契约 —— 既有判据全绿。
- [x] 排水口只有一处声明：两个宿主各自实现它，端口核心既不认得窗口也不认得定时器（今天真的接上的只有窗口宿主那一份；命令行那一份是票 03）。
- [x] 一台进程里至多一台宿主是类型上的事实，不是靠纪律（私有构造 + 四个拷贝 / 移动删掉 + 函数局部 static 那唯一构造点；反证走真构建系统：`mmdm::SessionHost second;` ⇒ C2512、拷贝 ⇒ C2280）。
- [x] 窗口那一跑里"窗口自己的事"（视口、状态栏、菜单）仍由界面层持有。
