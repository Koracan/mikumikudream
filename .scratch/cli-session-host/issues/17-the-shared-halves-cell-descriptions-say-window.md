# 17: 共享那一半的几格说明还是窗口口径

**What to build:** 把声明里**共享那一半**（两台宿主都有的那部分）中仍然把**窗口**当行为者的几格说明改成按事实说 —— 它们**随 `--api-json` 发给每个客户端**、又渲染进随包文档，所以每一格说错都是产品在说错。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## 现象（票 16 收口时按「只报不改」交上来的，逐格点名）

`src/control/control_port_declaration.cpp` 共享那一半里：

1. `response_fields` 的 `duration_ms`：`… on the window's thread, or on the wire thread …` —— **票 15 已经把渲染器那四处改成 the host's thread**（那四处是掉队的一份），这一格是**同一句话剩下的那一份**。
2. `control` 块 `running`：`the request the window's thread is running right now` —— 同一件事（那条线程是**宿主**的）。
3. `response_fields` 的 `state`：`(the same readings the window shows)` —— **无窗口那台上没有任何界面在显示它们** ⇒ 这个括号在那台上是假的。
4. op `phases` 的 summary 与 phase `viewport_beat_present`：`the half of that beat that reaches the window` / `handed to the window's viewport widget` —— **需要先查清**：那一相在无窗口那台上到底有没有、有没有被记账（`phases` 那一行自己的注释说无窗口那台读得到这一块，但**这一相**是不是例外要读实现）。

**边界（别扩大）**：界面层那一半（`window` / `widgets` 那些 op、`widget_fields`、界面层那一块的格子）里出现 window 字样的地方**是对的**（只有声明了那一层的前端才有）⇒ **不许动**。`api_doc_prose.md` / `skill_prose.md` 里的 `the window's own readings / file dialog` 同理（那是界面层自己的能力）。

## 要判的东西（不变量）

**共享那一半的每一格说明，在每一台宿主上都必须是真话**；只有**界面层那一半**的格子才可以说窗口（那一半只有真的声明了它的前端才有）。**一处来源**：能机器报的事实从出口报，说明书只写机器报不出来的。

## 验收

- [ ] **逐格先查事实再改**：每一格改之前，说清它今天**为什么不是真话**（读实现给出证据：那条线程是谁的 / 无窗口那台上有没有显示 / 那一相在不在）。**查不清的就别改**，报上来。
- [ ] **改法照票 16 立下的形状**：共同的写成通例，窗口那台多出来的写成「**a host with a window … as well**」（别把「三处」当通例、也别把窗口整个删掉）。
- [ ] **一处来源仍绿**：改完 `docs/CONTROL-PORT.md` 与 `--api-json` 那份**逐字节相等**那条检查仍 rc=0（`check_portable_docs.check_control_port_doc`）。
- [ ] **会失败的路**：手改**包内文档**那一行（出口不动）⇒ 必须红并点名（票 16 已经证明这条会红：`control-port-field-drift: … documented as …, the export declares …`，而且打包器更早会因 `the size of docs/CONTROL-PORT.md does not match` 拒绝产 zip）。给红 → 绿的原始输出。
- [ ] **反证的另一半**：只改说明书（不改出口）**不会红** —— 这一条要**如实写清**（说明是散文，判据钉的是「文档 == 出口」这件事本身；票 16 的反证 A 就是这个结论），免得下一个人以为「改说明」有判据保护。
- [ ] 读数：`mise run build` + **全量档 + 自检档**各一趟 0/0/0（**不要**单独跑快档）；随包那一份用 `mise run portable-build` + `python tools/pack_portable.py --stage-only` 重新渲染核过（**不要**跑 `mise run pack`）。**全量档使用权按当时纪律向 tech lead 要**。
- [ ] 不许放宽 / 跳过 / 把 `unknown` 当绿（这一台机器上 `worker … died with rc=1` 是已知的负载型假红 ⇒ 原样重跑一次）。

## Comments

- tech lead 记（2026-10-16）：这一条是从 **票 16** 的收口报告里长出来的 —— 它按「只报不改」把这几格逐条点了名（`我先不动，请你裁`），因为它发现改它们的**事实依据各不相同**（有的只是措辞掉队、有的是「无窗口那台上这句是假的」，还有一格**要先查清那一相在不在**）⇒ 与票 16 那一批**不是同一个事实**，所以另立一条。
- 与这一族相邻的两处已经收口：`the host's thread` 那四处措辞（票 15）、随包 README 与端口文档引言的「宿主」口径（票 16）。**这一条是同一族剩下的最后一撮**（按票 16 的 grep：`i18n/catalog.tsv` 与 `mcp/` 已经 0 处）。
