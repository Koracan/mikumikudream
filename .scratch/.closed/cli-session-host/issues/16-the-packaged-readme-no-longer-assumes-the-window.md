# 16: 随包 README 的那一节不再假定「那个窗口」

**What to build:** 把随包交付的 README 里**只在窗口那台上成立**的说法改成按「宿主」说 —— 交付的文本是**产品**，它说的每一句都必须在**每台宿主**上成立（这是这一批一路立下来的同一条口径：`docs/**` 的副本可以过期、可以删，但**随包发出的文本要与事实一致**）。

**Blocked by:** None (can start immediately)

**Status:** landed（main `92f4963b` 一笔 3 个文件 + 我补的一笔：散文源里那两个词）

## tech lead 复核（我自己做的）

- **key 集合没变**（我两边各数了一遍）：`i18n/catalog.tsv` **317 行**、`git show HEAD~1:i18n/catalog.tsv` 也是 317 ✓；改的是 `readme.control_port.heading` 与 `readme.control_port.note.loopback-only` 两种语言各一行 ✓。
- **改后的原文我读过**（en/zh 四条 + 声明里 `port` 那一格）：共同的写成通例、窗口那台多出来的写成 `a host with a window … as well` ✓ —— 正是我要的形状（**不把「三处」当通例、也不把窗口整个删掉**）。
- **交付面我独立核过**：`mise run portable-build` + `python tools/pack_portable.py --stage-only` ⇒ **127 个 `[OK]` / 0 个 `[FAIL]`**，且包里那一份里已经是 `- The client connects to the number the host reports.` ✓（见下我补的那一笔）。
- **它那条诚实负读数我认**：把声明里那一格的说明改回窗口口径 ⇒ **不红**（说明是散文，判据钉的是「**文档 == 出口**」这件事本身）—— 它**没有**把这条说成「有判据保护」，也没因此给散文加判据 ✓。它随后找到了**真正**钉住一处来源的那一环：手改**包内文档**那一行（出口不动）⇒ `control-port-field-drift` 红并点名两侧原文；走打包器更早被 `the size of docs/CONTROL-PORT.md does not match` 挡住并**拒绝产 zip**（`build/test-tmp/t16/redB.log`）✓ 这一对读数正是这一族该有的形状。
- **档位**：它跑的是全量档 **3170/0/0/0/0**（`build/test-results/20261016T131428Z-full-j8.txt`，含 `[STAGE] name=package rc=0`）+ 自检档 **266/0/0/0/0**（`…131656Z-self-test-j8.txt`），都在**提交的同一字节**上 ✓；另外那一族 `test_84*|test_108*|test_118*` **194/0** ✓。

## 我拍的四件（它问的）

1. **散文源第 34 行那一句（`The client connects to the number the window reports.`）：我在它收口后自己补掉了 —— 两个词，`the window` → `the host`。** 理由：那是**同一个主张**（客户端连的是这个号、报这个号的那一台是宿主），留在原地就是这一票没做完的一半。**验证**（只碰散文 ⇒ 只重跑判它的那一族，不白烧一趟全量档）：`mise run portable-build` + `--stage-only` ⇒ **127 `[OK]` / 0 `[FAIL]`**；`mise run test --pattern 'test_84*.py|test_93*.py'` ⇒ **176 / 0 / 0 / 0 / 0**。**顺带一条现场**：我先用 `--no-build` 跑那一族时被**陈旧二进制守卫**正确挡下（`refusing to run the tests on a stale binary … exe mtime` —— 因为合并 16 之后我没重建 `build/mmdm.exe`），带构建重跑才绿 ✓ 守卫按设计工作。
2. **声明里那几格窗口口径（`duration_ms` / `running` / `state` / `phases` 两句）：另立票 `17`**（不同的**事实**、而且其中一格要先查清那一相在无窗口那台上到底有没有）—— 见 `.scratch/cli-session-host/issues/17-…md`。
3. **heading 覆盖的是默认（窗口那台可以用 `--no-port` / 偏好文件关掉）：不加**。这一票要的是「把假话改成真话」，不是「把角落写全」；`a host opens one at startup` 说的是默认行为，真话；写全会把一句标题变成一句条款。
4. **随包 README 至今没教 `mmdm.exe --session start`：记在这里，不另开票**（也**不**改 key 集合）。判据：那句标题**有前指** —— 同一节的 `readme.control_port.doc` 就写着「这一层协议本身写在随包那份 `docs/CONTROL-PORT.md` 里（怎么找端口号 …）」，而那份文档**已经**按「两台宿主」写清（票 16 补的那一半）✓。要不要在 README 里教起宿主这件事，是**产品文档覆盖面**的问题，请你拍（要就说一声，我立票）。

## 现象（票 09 收口时报上来的，它按票面边界没动）

`i18n/catalog.tsv` 里那两条随包 README 的字符串：

1. `readme.control_port.heading` = 「Control port (the GUI opens one at startup)」 —— 今天**没有窗口的宿主也会开一个端口**（`mmdm --session start`，票 03 起），所以这句话只说了**其中一台**。
2. loopback 那一条里「端口号在**状态栏** / stdout / 文件三处」—— **状态栏那一处只对窗口那台成立**（命令行那台没有状态栏）。

这两条是**交付文本**（随包 README 由 `i18n/catalog.tsv` 供料），由 `tests/test_82_i18n_catalog.py` / `tests/test_93_*` 那一族判**集合**（该有的 notice 在不在），不判措辞 ⇒ **改词不会放宽任何判据**，但**必须**保证集合不变。

## 验收

- [ ] 那两条（以及相邻的、同样只在窗口那台上成立的说法）按**宿主**重说：一台宿主会开一个端口；读数在哪几处能看到**按那台宿主自己**说（命令行那台是 stdout + 端口文件，窗口那台多一个状态栏）。
- [ ] **`i18n/catalog.tsv` 的 id 集合与条数一个不差**（判据钉的是集合；贴 `test_82` / `test_93` 的读数）。
- [ ] 随包那一份 README 重新渲染出来核过（`mise run portable-build` + `python tools/pack_portable.py --stage-only`，**不要**跑 `mise run pack`）。
- [ ] 读数：`mise run build` + **全量档 + 自检档**各一趟 0/0/0（**不要**单独跑快档：它是全量档的子集）。**全量档使用权按当时纪律向 tech lead 要**（同一时刻只有一个人跑）。
- [ ] 不放宽 / 不跳过 / 不把 `unknown` 当绿（这一台机器上 `worker … died with rc=1` 是已知的负载型假红 ⇒ **原样重跑一次**，别改判据）。

## Comments

- tech lead 记（2026-10-16）：这一条是**票 09 的诚实缺口**变成的票 —— 09 的四条勾不含 README（它按边界没动，并把事实报了上来）。立票的理由与这一批其它几处一致：**交付文本即产品**，而这一批让「没有窗口的宿主」变成了一等公民，于是那条只在窗口上成立的说法成了**假话**。
- 与 `.scratch/docs-lose-the-pointers/` 那条票**不同**：那一条管的是 `docs/**` 里**会过期的副本**（处置是删）；这一条管的是**产品的交付文本**（处置是**改对**，因为它不是副本、是产品的一部分）。