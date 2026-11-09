# 06: 撰写迁移表：算子的可写面

**What to build:** 账本第二份。行 = 一条算子（名字取自注册表）+ 它今天带的是哪一半 + 它的新可写面（空 / 只写视图 / 写编辑数据）+ 归属批次（按算子组），另附每一处上下文调用点的位置。判别一组的依据是它读写的输入是否相同，不是它住在哪个文件。表放在 `.scratch/session-as-values/migration/writes.md`。

**Blocked by:** 03

**Status:** resolved

- [x] 表的行数与注册表里的算子名字数一致
- [x] 每一行给出新可写面与归属批次
- [x] 标出迁移期内必须保持旧上下文类型的那几组，并说明为什么它们不能先迁
- [x] 不出现"等下一轮再收"这类没有归属的说法

## Comments

落地：`.scratch/session-as-values/migration/writes.md`（338 行，110 行 = 有窗口那一跑的算子数）。两个数：有窗口 110（`build/mmdm_gui.exe --api-json`，需要把 `.dsh/qt/6.11.2/msvc2022_64/bin` 放进 PATH，否则 rc=127 且 stdout 为空），无窗口 69（`build/mmdm.exe --api-json`，`src/cli/interface_layer_operators.cpp` 交空表）；差的 41 条全在界面层，行名后标 `†`。

十三组按读写的输入分：G1 读数 17、G2 诊断账 11、G3 窗口 14、G4 视图的写 12、G5 写编辑数据 27、G6 撤销重做 2、G7 会话那份值 2、G8 出口 5、G9 渲染帧与截图 2、G10 一拍一次 4、G11 输入 12、G12 `flush`（可写面=删除，批次 10）1、G13 世界 1。可写面的分布：`{}` 56、`{view}` 19、`{document}` 26、`{document, view}` 8、删除 1。

核对（我在主检出上逐条复核过，与它报的一致）：算子行 110、带 `†` 的 41、每行五格无空格、可写面只取那五个值；两个登记表的行数与名字与 `--api-json` 相同；`structure_key` 那一处由借条改判为读上下文（与 api-json 的 readonly 对齐）。
