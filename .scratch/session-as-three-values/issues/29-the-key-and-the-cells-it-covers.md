# 29: 键说全了，比对的格也要说全

**What to build:** `test_426`（"同一把键给同一份字节"）今天只比 `STATE_CELLS` 里点名的那些格，而 `AppStateStamp` 覆盖的格比它多。凡是**在键里**的格，都必须是这把键的函数，因此都该被比对；只有**不在键里**的格才可以不比，并逐格写清它为什么不在这把键里。

**Blocked by:** None

**Status:** ready-for-agent

实测（票 12 的报告）：`AppStateStamp` 十四格，答案里**不在键里**的只有 (s        ) => Q + s + Qchanges(s        ) => Q + s + Q（派生存储自己的重算计数）；(s        ) => Q + s + Qsurface(s        ) => Q + s + Q（哪条门问的）也不在键里。而今天不比对的格里有：

- (s        ) => Q + s + Qdirty(s        ) => Q + s + Q（键：存盘点）、(s        ) => Q + s + Qundo_depth(s        ) => Q + s + Q / (s        ) => Q + s + Qundo_cursor(s        ) => Q + s + Q（键：撤销几格与游标那格值的身份）、(s        ) => Q + s + Qhistory_cell_identity(s        ) => Q + s + Q（同上）、
- (s        ) => Q + s + Qrender_device(s        ) => Q + s + Q（键：同名格）、(s        ) => Q + s + Qproject_path(s        ) => Q + s + Q（键：同名格）、(s        ) => Q + s + Qfrom_project(s        ) => Q + s + Q（键：编辑身份）、
- (s        ) => Q + s + Qload_end(s        ) => Q + s + Q（装载记录）、(s        ) => Q + s + Qmodel_reference(s        ) => Q + s + Q（工程文件写下的引用）。

- [ ] 逐格判：它在不在这把键里（键的哪一格盖住它）
- [ ] 在键里的**加进比对**；不在键里的逐格写一句为什么
- [ ] 每加一格，给一条**从外面伪造**的反证：改那一格的来源（改存盘点 / 走一步撤销 / 换渲染设备 / 换工程路径），答案里那一格必须变；反证不许在产品里改一行
- [ ] 判据主张不变（同一把键同一份字节），只是把"格"说全；件数净增减 ≤ 0

## Comments

票 12 的原文：「不比较的格逐格写理由（(s        ) => Q + s + Qchanges(s        ) => Q + s + Q、(s        ) => Q + s + Qdirty(s        ) => Q + s + Q、(s        ) => Q + s + Qundo_depth(s        ) => Q + s + Q、(s        ) => Q + s + Qundo_cursor(s        ) => Q + s + Q、(s        ) => Q + s + Qhistory_cell_identity(s        ) => Q + s + Q、(s        ) => Q + s + Qfrom_project(s        ) => Q + s + Q、(s        ) => Q + s + Qproject_path(s        ) => Q + s + Q、(s        ) => Q + s + Qmodel_reference(s        ) => Q + s + Q、(s        ) => Q + s + Qload_end(s        ) => Q + s + Q、(s        ) => Q + s + Qrender_device(s        ) => Q + s + Q、(s        ) => Q + s + Qsurface(s        ) => Q + s + Q）」。其中多数在键里——键里有的却不比，等于"键说全了，没人验"。

