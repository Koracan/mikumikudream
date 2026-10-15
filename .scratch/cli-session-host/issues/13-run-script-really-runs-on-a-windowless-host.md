# 13: 没有窗口的宿主上，跑脚本那条请求真的跑得动

**What to build:** 拿掉“没有视图就不给跑脚本”那道闸：没有界面层的宿主上，那段脚本与有窗口那台一样**真的跑起来**，它看见的是**宿主自己那份会话**，跑在宿主那条线程上、由串行队列一次一条地取。语义变了的那一处要写下来并判得住：**请求不再整条被拒，拒绝落在“那一条能力”上** —— 脚本里点到界面层那些能力（进口界面层那个出口、问一句、截图那类）按名拒绝、什么都没做。随包那条路里也要跑一条脚本。

**Blocked by:** 12

**Status:** landed（落地：main `049cf1ce` 一笔）。**tech lead 复核**：

- **主树集成档（权威读数）**：快档 **2762/0/0/0/0**（510.9s）+ 集成全量档 **3167/0/0/0/0**（974.4s，0 条非 pass）+ 自检档 **266/0/0/0/0**（那一趟）。
- **一处集成补丁（我做的，必须记）**：批 7 把 `tests/test_92_control_port.py` 拆成「入口 + 共用件 + 四份」之后，本票新加的 `tests/test_138` 报 `ImportError: cannot import name 'bypass_problems' from 'test_92_control_port'` —— 那个名字现在住在 `tests/control_port_support.py`，而入口的**再导出名单是按「拆分前那批读点」定的快照**（本票那份判据当时还不存在）⇒ 两票各自绿、**合到一起才红**。我按入口自己的口径把名字加进再导出并注明读它的是谁（`main` `76a270c2`）⇒ `test_138` 21/0 转绿，整档重跑全绿。**教训**：拆分那一族再导出的名单是快照，新读法要么从 `control_port_support` import、要么把名字加进名单 —— 我已把这个形状发给票 14（它要走同一片 import 面）。
- **它那棵树的读数**：`mise run build` 绿；快档 `2762/0/0/0/0`（468.4s，`build/test-results/20261015T142827Z-fast-j8.txt`，它自己那趟与我复核那趟都是 2762 —— 那一版的 base 上 `test_92` 还没拆、`test_io_docs_pins` 还在，所以数比 main 多）。**它没跑 `--tier full`**（集成归我）。
- **一处无效读数（我造成的，如实记）**：我在它那棵树里跑的 `--tier self-test` **报构建失败**（`FAILED: [code=4294967295] mmdm.exe` / `cmake --build rc=-1`）—— 原因是我**在那一趟构建之下把它的分支 rebase 了**（源码在编译中途被换），不是它的问题。那一趟不算数；**权威读数是主树那趟集成档**（见下），另加我在主树重跑的快档 + 自检档。
- **我自己写脚本端到端核过四条**（不看它的判据）：
  - **① 无窗口那台上脚本真的跑、驱动的是这一台自己的会话**：一条 `run_script`（装载模型+动作 → `set_preview export` → `set_frame 15` → 点名读数）⇒ `ok=true refused=false exit=0`，脚本自己印 `BONES 4 FRAME 15 END 40 HASMOTION True`；**随后经端口读 state 得到同一批数**（`has_model=True has_motion=True bones=4 frame=15 end=40`）。
  - **③ 拒绝落在"那一条能力"上、请求本身成功**：同一段脚本里 `import mmdm_gui` 与 `invoke_operator('window')` 各得一句**具名**答复（import 那句是票 10 的唯一载体："this front end has no window layer at all…"；`window` 那句是"needs a window to run in and this call carries no interactive context"），脚本自己接住它们、跑到 `END`；**答案 `ok=true exit=0`**（不再是整条请求 rc=2）；**state 一格未动**（前后逐格相同）。
  - **④ kill 收得掉一段不合作的死循环**：卡住时 `control.running={"op":"run_script","connection":1,…,"running_ms":1122}`；`kill` **0.06s** 答出、`exit_code=0`、`control.killed` 点名那条 `run_script`、text 说清"打断落在纯 Python 字节码处"；被打断那段脚本自己的答案 `exit_code=1` + traceback（`KeyboardInterrupt`）；杀完普通请求照答、再 kill（没在跑）`exit_code=1`。**（我第一遍把 `killed` 读成了顶层格、报了 `None` —— 那是我读错格子，`killed` 住在 `control` 里；第二遍读到的是上面这份。）**
  - **② 两台宿主同一段脚本同一个结论（脊梁）**：我**直接从它存下的两份原始答案**复核（`build/test-tmp/t138-evidence-drop/t138-evidence/answer-host-with-*.json`，我另写脚本按它声明的四个格子 `pid/port/duration_ms/queue` 掩掉再算）：**掩后 sha256 相同**（两侧各 1807 字节）、**那四格的值确实不同**（pid 785228/792728、port 1608/1604、duration_ms 278/176、queue.polls 11/34、waited_ms 21/53）、**键集相同**、**其余 16 格一格不差**（含 `state` 那一块与脚本自己印的 `text`）。（我自己另起一台窗口宿主复现②时没起来 —— 我手工起的 `mmdm_gui.exe` 没带上 Qt 运行时，这是**我的环境**问题；② 以它存下的答案 + 我按同一口径复算为准。）
- **它做的两条产品级先红 → 后绿我核过形状**：闸还在时那条请求整条被拒（`test_138` 20 例里 15 红，读数逐字是那句 `needs the session access a script is bound to`）；载体被换掉一句话时 `test_138` 红 2 + `test_137` 红 4 并点名 `does not say which layer this front end has not got ('window layer')`。
- **契约未改的证据**：`kill` 那两条形状读的是 `tests/test_92` 既有的 `control_class_problems` / `bypass_problems`（**同一份实现，没抄第二套**）；`do_kill` 与 `exit_code_*` 一个字节未动；`needs_a_view_refusal` 已随闸一起删掉（我 `grep` 过：0 处）。

**拍板（它问的两处）**：① `src/control/host_session_access.cpp` 那两条界面层问法的回落改成 `missing_interface_layer_reason(entry)` —— **认**（原来那句在无窗口宿主上说的是错的事实："needs a window… ctx == nullptr"）；它**没有行为判据**（那条路在没有界面层的二进制里到不了：`import mmdm_gui` 先拒绝、`py_ask_choice` 那个 TU 不在 `mmdm.exe` 里），所以它把这一处挂进 `test_137` 的**回落表**（问那一处恰好一次、自己不带着那句话）—— 这正是那张表存在的理由。② `test_137` 那一臂跟着行为改（读"在那台宿主上跑一段代码站到那个出口那一步 ⇒ 同一句具名的话 + 它后面那一句没跑 + **请求本身不是拒绝**（rc=1 而不是 2）"）—— **认，不必再挪到 138**：137 判的是"那一层缺席在这台前端的每一处载体上同码同句"，138 判的是"脚本真的跑得动"；两条各管一面，搬家只会让两边的账都变糊。
③ 它报的"前端记录那一行在无窗口那台上**暂时没有读者**"—— **认，本票不加格子**（加一格就是新字段，本票禁止）；记在这里：今天那一行由端口收尾写进会话自己的前端记录（契约与窗口那台逐字相同，`test_126` 判窗口那台），无窗口那台上没有一条请求读它。**将来若要有读者，那是一条新票的事**（要么给端口开一格、要么让 14 顺手看）。

- [ ] 没有界面层的宿主上：一段脚本真的跑起来，并且能驱动宿主自己那份会话（装载 → 擦洗 → 点名读数）。
- [ ] 同一段脚本在两台宿主上给出同一个结论（除窗口那几块读数）；这类判据的期望值**一个字节不动**。
- [ ] 脚本里点到界面层那些能力：**那一条能力**按名拒绝、什么都没做；请求本身不再因此被拒。
- [ ] “杀掉正在跑的那条”那条请求收得掉一段不合作的死循环（边界照旧：打断落在纯 Python 字节码处）；它的契约与退出码一个字不改。
- [ ] 净化环境里，随包那个命令行程序当宿主的路上真的跑得动一条脚本（包验收里的一条臂）。
- [ ] “谁跑、一次一条、取消只有哪一条请求”这三句跟着进随包文档那件事（票 15）。

## Comments

- 边界：这一票让**端口那条路**在无窗口宿主上成立；起了宿主又在**同一个进程里**顺手跑脚本那条前台手势仍是另一件事（另开一票）。
- 没有界面层时，`import` 界面层那个出口本来就已经有具名缺席（句子里点名“这一版没有这一层”）；这一票只是把它的载体从“整条请求被拒”换成“那条能力自己拒绝”。
