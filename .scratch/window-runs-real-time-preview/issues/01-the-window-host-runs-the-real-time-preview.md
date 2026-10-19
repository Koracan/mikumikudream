# 01: 窗口那一台「会话起在实时预览」这句话现在没有人判

**What to build:** 给「窗口宿主把会话起在实时预览」补一条判据。原来那条判据（`test_141_the_sources_say_it` 里只许 `src/gui/shell.cpp` 出现 `the_host_starts_the_session_in(kPreviewRealTime)`）在 `shape-criteria-read-the-product` 那一票里被删掉了：它锚在源码的一句话上，而那句话在 offscreen 平台上是假的 —— 窗口宿主按「有没有真窗口」判自己，offscreen 上它会话起在导出预览，所以产品侧读不出来。

**为什么它是真事：** 窗口那一台跑实时预览是产品的一条承诺（窗口里编辑时看到的是实时的），今天没有任何外部行为判据看着它。

**Blocked by:** 无

**Status:** ready-for-agent

- [ ] 判据跑在**真窗口**上（`QT_QPA_PLATFORM=windows`；`tests/window_ledger.py` 里为此登记一次冷启），读会话状态那一格 `preview`，要求它是实时预览。
- [ ] 反证：让窗口宿主不设那一格（用产品的缺省），判据必须红并点名读到的预览。
- [ ] 反例臂：同一份判据在**无窗宿主**上读到的是导出预览（那是有意的），两条臂同一次跑内取，避免把「平台」判成「产品坏了」。
- [ ] 若产品侧缺一条「这一台宿主把会话起在哪个预览里」的机读读数，就补那条读数（它会话状态里已有一格 `preview`，先确认它能不能表达这件事，再决定要不要新增）。
