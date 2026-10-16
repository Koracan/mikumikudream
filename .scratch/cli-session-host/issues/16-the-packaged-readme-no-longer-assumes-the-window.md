# 16: 随包 README 的那一节不再假定「那个窗口」

**What to build:** 把随包交付的 README 里**只在窗口那台上成立**的说法改成按「宿主」说 —— 交付的文本是**产品**，它说的每一句都必须在**每台宿主**上成立（这是这一批一路立下来的同一条口径：`docs/**` 的副本可以过期、可以删，但**随包发出的文本要与事实一致**）。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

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