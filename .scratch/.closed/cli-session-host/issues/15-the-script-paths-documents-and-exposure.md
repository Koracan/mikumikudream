# 15: 脚本那条路的文档与暴露面（票 09 的补充）

**What to build:** 票 09 说清的是“两个号各升一次 + 文档不再假定那个窗口”。这一票只补它没有的那一份**脚本口径**：脚本在两台宿主上都跑；一次一条、跑在宿主那条线程上；取消只有“杀掉正在跑的那条”那条请求；以及**如实写下的暴露面** —— 起会话 = 在本机开一个只绑回环、无鉴权、能跑任意脚本的端口，所以用完要收掉它（“它做过什么”读会话账，不留日志文件）。票 09 正在被做，**不改它的票面** —— 这一票是它的补充。

**Blocked by:** 13

**Status:** landed（main `6e65878a` 一笔，3 个文件：`tools/control_port_doc.py` / `tools/control_port_prose.md` / `tools/skill_prose.md`；没动 `tests/`、`src/`、`i18n/`，没升两个号，没加 op / 字段 / 块）。

## tech lead 复核（我自己做的）

- **文件面**：`git show --name-only` 逐个读过 —— 只有那三个；`git log main..clihost/15` 只有一笔。
- **我自己渲染了一遍**（不看它的渲染件）：`mmdm.exe --api-json` + `tools/control_port_doc.py::control_port_doc_text()` ⇒ 405 行，`control_port_doc_problems -> (none)`；三句都在**渲染出来的**那一行上（`- served by: every host`（`run_script`）、`- envelope: the host's thread - it takes one request at a time, in the order they arrived`、`### kill` 那一节 + 散文里 `the one request that stops work already running is kill`），② 那一句（`take down rather than leave listening`）也在。
- **我去核了那句话的源头**（这是它没做的事）：`src/control/control_port_declaration.cpp` 里 `run_script` 那一行**住在 `control_port_shared_ops()`**（第 69 行）⇒ 「每台宿主都服务它」是声明的**事实**，不是散文的说法；`kill` 那一行第 4 格 `control=true` ✓；而且那几行自己的 `why` 早就写的是 **the host's thread**（`kill` 那行：`it has to answer while the host's thread is stuck`）⇒ 它改的那四处「window's thread → host's thread」是**把掉队的那一份追上**，不是发明。CLI 那份出口报 6 条 op（`status / run_operator / run_script / phases / kill / quit`）且**界面半整块缺席** ✓ —— 与 `- served by: every host` 一致。
- **两档读数我重跑过**（它那棵树）：快档 **2762/0/0/0/0**、自检档 **266/0/0/0/0** ✓ 与它报的一致。
- **它那两条先红我读过原始输出**（改名 `run_script` ⇒ 两条判词点名 + `48 tests FAILED(2)`；翻掉 `kill` 的 `control` ⇒ `control-port-the-one-cancel` 点名 + `FAILED(3)`），两者各自改回重建后转绿。

## 我自己补的一条判据体检（说清「哪些话是机器看得住的」）

我拿渲染出来的文本做**内存里**的改动（不改磁盘），逐项看判据会不会红：

| 我动的 | 判据的反应 |
|---|---|
| 把 `run_script` 那行改成「只有声明了这一层的前端才服务」 | **红**：`control-port-op-served: run_script …` + `control-port-script-path-every-host …`（六条 op 各点名一条） |
| 整节删掉 `### run_script` | **红**：`control-port-op-missing` + `control-port-script-path-every-host: the document has no section for the request run_script` |
| 删掉暴露面那一句（`take down rather than leave listening`） | **不红**（`(none)`） |
| 删掉「只有 kill 这条请求能停正在跑的活」那句散文 | **不红**（`(none)`） |

**裁定：这个形状是对的，不必补判据。** ① 与 ③ 的**事实**由出口那几行（`served by` / `envelope` / `control`）判住 —— 那是**从声明渲染出来的**，声明一歪就红；而那两句是**散文**（文档是副本），给副本加判据正是我们这一批在拆的反面（`PHILOSOPHY.md` `「代码是事实，文档是副本」`）。所以：**三句里前两句（跑在两台上 / 一次一条）与第三句的「哪封信封 / 控制类」那一半是机器看得住的；它们各自的文学说法不是** —— 这一条记在这里，免得以后有人以为那两句被钉着。

## 拍板（它问的四件）

1. **那两条承诺判据的住处**：**留在 `tools/control_port_doc.py`**（渲染与判据同一份实现，先例 `DOC_SECTIONS`）—— 这一票的产物是**渲染出来的**文本，判「渲染出来的那一行说得对不对」属于渲染器自己那份判据；`tests/test_84*` 与打包那一侧 `check_portable_docs` 两个门槛都看得见它 ⇒ **一处实现、两个门槛**。**我已告诉 14：不要在 `test_108` / `test_118` 的 `CLAIMS` 里再抄一份**（同一件事两处判据，将来必然互相打架）。
2. **「the window's thread」→「the host's thread」这四处**：**算这一票的**。理由我核过：声明那几行自己的 `why` 写的已经是 `the host's thread`（`kill` 那行第 88-89 行）⇒ 渲染器那四处是**掉队的那一份**，留着它同一节里信封行说 host、表头说 window 会自相矛盾。**09 只需在「承诺一次说清」那一趟里统一口径**，不必把它当 09 的越界。
3. **逐 op `- served by:` 这一行**：**认**。它把「脚本在两台宿主上都跑」从**手写一句**变成**渲染一行**（来源是那一条 op 属于哪一半），代价是一行长度；这正是我们这一批要的方向（能从声明推出来的，就不要手写）。
4. **那处 `ImportError` 跨票交互**：已由我在 main 上补掉（`76a270c2`，把 `bypass_problems` 加进入口的再导出并注明读它的是谁）；它账里如实记了旧 base 那趟 `2741/0/1` → rebase 后 `2762/0/0/0/0`，我认这份记账。

## 留给 09 的（它列的四句 + 我要加的）

- 四句连同两个号一次说清：① `run_script` 每个宿主都服务（共享那一半）；② 宿主那条线程一次一条、按到达顺序；③ 停掉正在跑的活只有 `kill` 这一条、它由端口线程答；④ 起会话 = 在本机开一个**只绑回环、无鉴权、能跑任意脚本**的端口 ⇒ 用完收掉（不留日志文件，「它做过什么」读会话账）。
- 与本票同趟走的**文档形状**：逐 op 的 `- served by:` 那一行、两封信封行的文本、控制类表头 / why 前缀那四处 `the window's thread` → `the host's thread`。
- 那两条承诺判据现在住在 `tools/control_port_doc.py`（`SCRIPT_PATH_ON_EVERY_HOST` / `THE_ONE_REQUEST_THAT_STOPS_A_RUN`）；09 改措辞时它们照旧成立（判集合与行为，不判措辞）。

## 集成（我跑）

- 主树集成全量档 + `mise run pack`（渲染器改了 ⇒ 随包那两份文本与它们的判据必须过一遍）—— 读数：

- **主树集成全量档**：**3167 / 0 / 0 / 0 / 0**（1347.2s，0 条非 pass，`build/test-results/20261015T165834Z-full-j8.txt`）。
- **`mise run pack` 绿（rc=0）**：zip 建出来了（71 项 / 29,711,376 字节 / `sha256=2ecfdfa4…`，`build/lead-pack-15.log`）—— 这一趟是**必须**的：包验收会在**净化环境**里用**窗口那个程序的出口**渲染随包那两份文本（`CONTROL-PORT.md` / `SKILL.md`）并判它们（`check_portable_docs` 的 `check_control_port_doc` 就在那一串里）。读数逐条 `[OK]`，含端到端那两条现场（`--session start` ⇒ 端口文件与线上一致；`stop` 之后没人再听那个端口；走的时候没留下 `control-port.json`）。
- **一处与这一票无关的既有事实**（记着免得后来人当缺陷）：`mise run pack` 的 zip **字节不可复现** —— 这一次 29,711,376 / `2ecfdfa4…`，此前 29,705,222 / `09795843…` 与 29,705,220 / `39806416…`（同一批 71 项）。这是记录，不是缺陷。

- [ ] 随包端口文档与 SKILL 里说得出：脚本在两台宿主上都跑、一次一条、取消只有哪一条请求。
- [ ] 端口那三条事实（无鉴权、只绑回环、不是安全边界）旁边有一句“所以起会话要收掉”，不是留给人自己推。
- [ ] 文档从那一份声明渲染（一处来源）；判据钉集合与行为、不钉措辞。
- [ ] 与票 09 已经说过的那些**不互相顶替**：这一票只加它没有的那几句。

## Comments

- 安全面按用户的裁定：与窗口宿主**同一个信任模型**，不加起会话时的脚本开关；新的只有“持久”那一面，所以它必须在文档里被说出来。
