# 01: mcp 那条判据在 8 路并行下偶尔丢请求（桩上"请求字节没到"）

**What to build:** 让 `tests/test_98_mcp_can_act.py` 那两条墙钟型红不再出现 —— 先按 `diagnosing-bugs` 定位（是桩、是端口、是摊包、还是同机负载），再决定修哪儿；修完要有能失败的路。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## 现象（两次观察，都发生在同一台机器 8 路并行、且同时有别的树在构建 / 跑判据时）

1. 2026-10-14，票 02 的实现者那趟快档（8 路）：`test_98_mcp_can_act.TheUndoStackMovesTest` 红 —— 判词 `answered rc=0 without a config directory line`（它现场摊出来的 `build/test-tmp/t98-mcp-can-act/package/mmdm.exe --data-dir` 那一次没打出 config 那一行）。单独跑 test_98 = 35/0，整档重跑 2620/0。
2. 2026-10-14，拆长文件批 2 提交后第一趟快档：`TheVerbsSpeakTheCommandLinesArgumentsTest.test_the_act_the_deleted_verb_generated_goes_through_py` 红 —— 桩上"请求字节没到"（`got [] != expected …`）。原样重跑一次即绿，整档再跑 2620/0。
3. **2026-10-15，主树集成全量档（8 路，合入拆长文件批 6 之后）**：`TheOperatorVerbActsOnTheWindowTest.test_an_operator_that_needs_the_context_borrows_this_windows_session` 红 —— 判词与第 1 次**同类**：`[FAIL] mmdm-mcp: refusing: that program's --data-dir answered rc=0 without a config directory line (tried: …\build\test-tmp\t98-mcp-can-act\package\mmdm.exe)`。当时同机在跑三条票的树（08 / 10 / 12 各自构建与档位）＋这一趟集成档 ⇒ 全档 3123 pass / 1 fail（结果文件 `build/test-results/20261015T103939Z-full-j8.txt`）。**单独重跑两次都绿**（各 35/0，见 `build/lead-t98-rerun1.log` / `build/lead-t98-rerun2.log`）。

两次都**不是**被测产品的改动引起的（一次是纯搬位置，一次只动了判据模块的切口）；两次都在**同机负载高**时出现；两次**重跑即绿**。

## 纪律提醒

- 按 `docs/agents/test-disciplines.md` §1.3 先排除四个候选（控制组 / 通道 / 现场 / **环境**），**不许**放宽容差、不许把用例排除出去当"修好"；"复现不出来的超时红不当产品缺陷修"那条也适用 —— 所以**先做出能重复打出来的复现**，再动手。
- 这是判据机器自己的缺陷（假红会吃掉整跑的可信度）。修完要有**能失败的路**：一条能重复打出来的复现（例如把并发度或那一段时序钉住），并贴"先红 → 修好 → 转绿"的原始输出。
- 若根因在**产品**（端口半关、写答案的时序），那就按产品缺陷修，并在票面写清是哪一条不变量被破坏。

## 验收

- [ ] 复现手段写进票面（命令、并发度、大约重跑几次能撞上）。
- [ ] 根因换成一句**可检验**的话（不是"偶发"）。
- [ ] 修完之后：能失败的路 + 先红 / 后绿的原始输出；快档 + 自检档读数与结果文件路径。
- [ ] 没有放宽任何余量、没有跳过任何用例。

## Comments

- tech lead 记（2026-10-14）：两次观察分别记在 `.scratch/cli-session-host/issues/02-host-object-and-drain-seam.md` 与 `.scratch/splitting-long-files/issues/01-…md` 的进度一节里；这一票把它单独收口。
