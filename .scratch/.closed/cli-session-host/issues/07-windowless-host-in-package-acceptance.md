# 07: 包验收里那条没有窗口的宿主的路

**What to build:** 解压出来的那个命令行程序，在**净化环境**里真的能当宿主：起会话 → 经端口读一次会话（含装载一个测试样机）→ 把它收掉。这一条进包验收：做不到就打不出包。

**Blocked by:** 05, 06

**Status:** landed（落地：main `2b7f8ac3`，一笔；rebase 后线性合入）。**tech lead 复核**（独立于它的自测：先在那棵树里重跑两档，再合进主树跑集成档；**并且我自己跑了两趟 `mise run pack`** —— 这一票的验收档）：

- **快档**（它那棵树）`passed 2720, failed 0, errored 0, skipped 0, unknown 0`（361.0s）；
- **自检档** `passed 260, failed 0, errored 0, skipped 0, unknown 0`（120.7s）；
- **集成全量档**（主树）`passed 3124, failed 0, errored 0, skipped 0, unknown 0`（819.6s，perf=44）；
- **`mise run pack`**：它那棵树 rc=0（155.31s）＋**合进 main 之后我又跑了一趟** rc=0（161.85s，`the zip is built`）。

**我读过的现场读数**（我跑的那两趟里，新那一条臂逐行都印出来了）：`the data root is the package's own (the program reports …)`、`--session start started a host and printed its port and pid: [SESSION] start address=127.0.0.1 port=9191 protocol=mmdm.control/5 pid=664752 authentication=none`、`the data root publishes the host in control-port.json and that file agrees with the printed line field by field`、`the status answer is a control-class answer: it carries the port's own account and no session readings`、`nothing is loaded in that reading yet (has_model=false, bones=0)：装载读数**有基线**`、`reading the session over the port now says the model is in it: has_model=true, bones=3 (the count the asset manifest gives)`、`the session names the very file that was carried in from outside the package`、`--session stop took that host down without being told a port number (it names port=9191)`、`after that gesture nobody is listening on 127.0.0.1:9191 any more`、`the host left no control-port.json behind on its way out`、`nothing in this run names the repository`。

**这一条判的是什么（我读了判据本体）**：它跑的是**包的一份副本**（就地跑会把 `config/control-port.json` 写进包里），工作目录与输入都在**包外且仓库外**；期望值取自**资产清单**（`assets/fixtures/manifest.json` 里的骨骼数与 sha256，不是手抄）；会话那一段判的是**装载前后的差分**（"真的装进去了"，不是"那条请求答应了"）；收尾那两条是"没人听了"＋"那份文件不在了"（控制组：前几条请求都连在**同一个**端口上，所以"连不上"是一次**变化**，不是碰巧）。**门槛接线我核过**：它在 `check_tree()` **末尾**被调（`tools/check_portable.py` 的 `:2198`），红 ⇒ `no zip is produced`；`self_test()` 里加了第 11 条反证。

**会失败的路**（它做的）：把包副本数据根的 `config` 那一格**堵住**（放一个同名文件）⇒ 判据红并点名 `control-port.json`，而未动过的副本照样绿（先红 → 修好 → 转绿都贴了原始输出）。**它据实报了一个反直觉的发现**：把 `config/` 目录**整个去掉**不会红 —— 产品自己会建它（实测照旧绿）；这个诊断我认，它把这个事实写进了判据的注释与 docs 的反证清单里。

**改的是什么**：`tools/check_portable.py`（+452/−22 ⇒ rebase 后 2397 行；新 `check_the_windowless_host_in_a_purified_env()` + `model_facts()` + 那几个 helper；线形状收成一处模块级 `ask_json_at()`，`PackagedPort.ask_json` 转发它、接口没变）、`tests/test_06_portable_package.py`（+43：那条臂 + 反证 9）、`docs/build/portable.md`（打包门槛那张清单补第 6 条 + 反证清单补一条）。**没动** `tests/run_all_collect.py`、别的判据模块、票面。

**它报的四件我全认**：① "去掉 `config/` 目录不会红"的诊断与改用"堵住那一格"；② 不必在这一条里再加"宿主进程映像名 / 没载 Qt"的读数（那读数住 `tests/test_133`；"净化 PATH 上没有 Qt"是**条件**不是读数，而票面明确说这一条判的是会话读数与端口状态）；③ 判据留在 `check_portable.py` 里对（"随包判据只有一份"这条性质比"文件短"重要；它 1983 → 2397 行这件事由拆长文件那一票负责，新加的那一节是自足的）；④ 它进**全量档**对（它需要打包产物，单跑约 13s）。

**留给 08 / 09 / 拆长文件那一票**：

- **08**：这一臂住在**包**那一层、自带净化环境与自己的数据根，与 `tests/*.py` 的宿主迁移**无关**；`test_06` 仍是全量档的"需要打包产物"模块 ⇒ `run_all_collect.py` 不用动（它也没动）。
- **09**（版本与承诺）：这里**没有**升协议号或 API 号、没有新增 op / 字段 / 块；判据读的协议号来自共享常量 `portable_common.PORT_PROTOCOL`（`mmdm.control/5`）与产品自己印的那一行 —— **09 若升号，这个常量（连同界面层那两条控制端口判据）本就要一起动**。
- **拆长文件那一票**：`tools/check_portable.py` 1983 → 2397 行；新加的那一节是自足的（`# ==== 包内那个命令行程序当宿主（票 07） ====` 起），将来拆它只需搬 `check_the_windowless_host_in_a_purified_env` + 它那几个 helper（注意 `model_facts` 与窗口路径共用）。

**它没做的一件事（我记下）**：没有整趟跑 `python tools/check_portable.py --root <包树> --self-test`（每条反证都会重跑一遍完整 `check_tree`，含 GUI 窗口路径；11 条就是几十分钟）。第 11 条它单独验过、并且在 `test_06` 的 proof 9 里先红后绿；**我补的是**：两趟真 `mise run pack`（它那棵树 + 主树）都走了那条门槛路径。

**一处观察（不是这一票的缺陷）**：zip 的字节在不同跑之间**不可复现** —— 它那趟报 29,705,222 字节 / sha256 `09795843…`，我那趟是 29,705,220 字节 / `39806416…`（条目数都是 71）。仓里今天没有"包字节可复现"这条承诺（`test_06` 判的是**内容哈希跟着内容走**，不是 zip 字节），所以这里只作为事实记一笔。

- [x] 在净化环境里（剥掉 PATH 上的 Qt 与 Python、清空全部 `MMDM_*` 变量、cwd 不在仓库里）整条跑完。
- [x] 判的是会话读数与端口状态，不看像素、不截图。
- [x] 这一条是包验收的一部分：不成立 ⇒ 打不出包（我实测过门槛：把那条手势的用词改掉 ⇒ `mise run pack` rc=2 且**没有新 zip**）。
