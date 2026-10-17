# 09: 承诺、版本与文档

**What to build:** 这一批的承诺变化一次说清并带版本：端口协议号与算子层那份 Python 出口的 API 号各升一次；"本宿主服务哪些请求"、按需块、少了那一格都写进随包生成的文档与 SKILL；mcp 与其文档不再假定"那个窗口"。

**Blocked by:** 04, 05, 06

**Status:** landed（main `f640e5ca` 一笔，14 个文件）。**这一批（cli-session-host）到此 01–15 全部 landed。**

## tech lead 复核（我自己做的）

- **两个号的真身**：从**它自己那棵树**的二进制读 —— `mmdm.exe --api-json` ⇒ `schema = mmdm.api/5`、`control_port.protocol = mmdm.control/6` ✓。
- **写点一处不漏（我另 grep 了一遍）**：它的树里 `mmdm.control/5` 与 `mmdm.api/4` **0 处**；带新号的确切 6 处代码 / 判据位（`src/cli/api_json.cpp` + `.h` 的注释、`src/control/control_port_declaration.cpp` 的 `control_port_protocol()`、`tests/api_json_support.py`、`tests/control_port_support.py`、`tools/portable_common.py`）+ ADR 补记 ✓ 与它报的 7 个位置一致。
- **判据没有被放宽**（我读的是它 commit 里的 pin 行）：`API_SCHEMA` `/4 → /5`、`PROTOCOL` `/5 → /6`、`PORT_PROTOCOL` `/5 → /6` —— 三处都仍是**一个确切的字面量**，没有 `!=` / `not in` / skip / 空针。`tools/portable_common.py` 那一份字面量是**有意的第二份**（包验收要比**解包后**那个二进制），这一点我认。
- **交付面（我独立读了包里那两份）**：`build/dist/stage/MikuMikuDream-0.1.0-win64-portable/docs/CONTROL-PORT.md` ⇒ `mmdm.control/6`、`…/docs/PYTHON-API.md` ⇒ `mmdm.api/5` ✓（渲染源是**窗口那个程序**的出口；它跑的是 `portable-build` + `pack_portable.py --stage-only`，**没跑** `mise run pack`，符合票面）。
- **反证**：它做了两条真反证（`kApiJsonSchema` 改回 `/4` ⇒ `test_84_api_json_exit` 红 1 并点名 the shape of the exit is pinned in the code；`control_port_protocol()` 改回 `/5` ⇒ `test_92_control_port` 红 2 并点名 the response does not report this version of the wire protocol），各自改回后转绿。它还做了一条**散文注入体检**（把新加的句子从渲染出来的文本里摘掉）—— 结论与票 15 同形：**事实**（哪一半声明它 / 带哪一块 / 哪封信封）被判据钉住，**文学说法**不被钉；它**没有**给散文加判据（对）。
- **它自己抓到并如实报的一件事**：第一次全量档期间它在跑动中改了一句散文 ⇒ **当场把那一趟杀掉重跑**（那趟不算数）。这个诚实度我认。

## 本批的收尾读数（一次，不重复烧机器）

票 09 rebase 到 main 之后，`git merge --ff-only` 是**快进** ⇒ 合进主树的那棵树与它自验的那棵树**同一字节**；而它那趟全量档是在**票 14 已落地的 main** 之上跑的 ⇒ **那一趟就是「14 + 09 都在里面」的收尾读数**：

- **全量档 `3170 / 0 / 0 / 0 / 0`**（535.4s，`build/test-results/20261016T104820Z-full-j8.txt`，含 `[STAGE] name=package rc=0`）+ **自检档 `266 / 0 / 0 / 0 / 0`**（86.4s，`20261016T105035Z-self-test-j8.txt`）。无 `worker … died with rc=1`、无 unknown。
- ⇒ 按用户「别白烧机器」的口径，我**不再**在主树重复跑一趟同样内容的全量档（快进合并没有引入任何新字节）。这一句是决定，记在这里。

## 拍板（它问的五件）

1. **ADR 补记：认。** `docs/adr/0041` 两条（两个号各一条、带理由）与 `docs/adr/0042` 一条（本批那两条纠错的事实）。先例就在仓里（ADR-0013 那次也是 Consequences 补记）；票面四条勾没点名 ADR，但「把这一批的形状一次说清」本来就该有决定记录。
2. **mcp 那句措辞换成 `no live host`：认。** 换词的理由是**事实变了**（今天没有窗口的宿主也发端口），不是喜好；跟着改的 5 处判据针仍钉「拒绝点名第一成因」⇒ 没放宽。（mcp 与它的文档是**随包交付的文本 = 产品**，所以这一处必须跟事实走。）
3. **随包 README 那一节：本票不动是对的，我另立 `16`。** `i18n/catalog.tsv` 的 `readme.control_port.heading`（Control port (the GUI opens one at startup)）与 loopback 那条里的「端口号在状态栏 / stdout / 文件三处」—— **状态栏那一处只对窗口那台成立**。它按票面边界没越界、并**报了上来** ✓；我把它立成 `16-the-packaged-readme-no-longer-assumes-the-window.md`（同一条口径：交付文本必须与事实一致）。
4. **`docs/adr/summary.md` 第 45 行那两个旧号：我顺手处置了** —— **删掉括号里的号**，不是改成新号。理由：索引里带着一份**会漂的副本**（它已经落后过一版），换成新号只是**重新计时**；号只该住在声明里（一处来源）。**不是**「那条决定当年说了什么」的历史 —— 历史在 ADR 正文自己的补记里。
5. **测试内部措辞（`NoLiveWindowTest` 与人话里的 window 字样）：留着** —— 不随包发出、没有判据读它；改名是无判据改稿。（将来若有人嫌它误导，那是一条独立的清理票。）

## 它自报的那处诚实缺口（我认）

勾 2 那句「**少了的那一格**」只能是散文：出口渲染不出「不存在的那一格」。它背后的声明事实（会话状态里没有那一格、服务哪些请求由 `- served by:` 报）被判据钉住 —— 注入读数已经给出边界。要连那句也钉住得让出口报「这一版会话状态有哪几格」，那是**加格子**的另一票。

- [ ] 两个号各升一次；机读出口与文档从**同一份声明**渲染（一处来源）。
- [ ] 随包文档与 SKILL 里不再有"那个窗口"这个前提。
- [ ] 端口那三条事实（无鉴权、只绑回环、不是安全边界）跟着"宿主"那一段一起说清。
- [ ] 判据钉的是集合与行为，不钉措辞。
